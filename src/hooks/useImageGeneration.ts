import { useState, useCallback, useEffect, useRef } from 'react';
import { apiService, GenerationRequest, JobStatus } from '@/services/api';
import { useToast } from '@/hooks/use-toast';

export interface GenerationState {
  isGenerating: boolean;
  jobId: string | null;
  status: JobStatus | null;
  imageUrl: string | null;
  error: string | null;
  progress: number;
  queuePosition: number | null;
  estimatedWaitTime: string | null;
}

export const useImageGeneration = () => {
  const { toast } = useToast();
  const [state, setState] = useState<GenerationState>({
    isGenerating: false,
    jobId: null,
    status: null,
    imageUrl: null,
    error: null,
    progress: 0,
    queuePosition: null,
    estimatedWaitTime: null,
  });

  const pollIntervalRef = useRef<NodeJS.Timeout | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  // Clean up on unmount
  useEffect(() => {
    return () => {
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, []);

  // Poll job status
  const pollJobStatus = useCallback(async (jobId: string) => {
    try {
      const status = await apiService.getJobStatus(jobId);
      
      setState(prev => ({
        ...prev,
        status,
        progress: status.progress || 0,
        queuePosition: status.position_in_queue || null,
        estimatedWaitTime: status.estimated_completion || null,
      }));

      if (status.status === 'completed') {
        // Stop polling and get the image
        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
          pollIntervalRef.current = null;
        }

        try {
          const imageBlob = await apiService.getResultImage(jobId);
          const imageUrl = URL.createObjectURL(imageBlob);
          
          setState(prev => ({
            ...prev,
            isGenerating: false,
            imageUrl,
          }));

          toast({
            title: "Image Generated!",
            description: "Your AI artwork is ready to download.",
          });
        } catch (error) {
          setState(prev => ({
            ...prev,
            isGenerating: false,
            error: 'Failed to load generated image',
          }));
        }
      } else if (status.status === 'failed') {
        if (pollIntervalRef.current) {
          clearInterval(pollIntervalRef.current);
          pollIntervalRef.current = null;
        }
        
        setState(prev => ({
          ...prev,
          isGenerating: false,
          error: status.message || 'Image generation failed',
        }));

        toast({
          title: "Generation Failed",
          description: status.message || "Something went wrong. Please try again.",
          variant: "destructive",
        });
      }
    } catch (error) {
      console.error('Failed to poll job status:', error);
    }
  }, [toast]);

  // Setup WebSocket for real-time updates
  const setupWebSocket = useCallback((jobId: string) => {
    try {
      wsRef.current = apiService.createWebSocket((data: unknown) => {
        const message = data as { type: string; data: { job_id?: string; status?: string; progress?: number } };
        
        if (message.type === 'job_update' && message.data.job_id === jobId) {
          setState(prev => ({
            ...prev,
            progress: message.data.progress || prev.progress,
          }));
        }
      });
    } catch (error) {
      console.warn('WebSocket connection failed, falling back to polling:', error);
    }
  }, []);

  // Generate image
  const generateImage = useCallback(async (request: GenerationRequest) => {
    try {
      setState(prev => ({
        ...prev,
        isGenerating: true,
        error: null,
        imageUrl: null,
        progress: 0,
        queuePosition: null,
        estimatedWaitTime: null,
      }));

      // Use test endpoint for development
      const response = await apiService.testGenerateImage(request);
      
      setState(prev => ({
        ...prev,
        jobId: response.job_id,
      }));

      // For test endpoint, the job completes immediately
        if (response.status === 'completed') {
          const completedStatus: JobStatus = {
            job_id: response.job_id,
            status: 'completed',
            progress: 100,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          };
          
          setState(prev => ({
            ...prev,
            progress: 100,
            isGenerating: false,
            status: completedStatus,
          }));
         
         // Get the result image
         try {
           const imageResult = await apiService.getTestResultImage(response.job_id) as { image_data: string };
           
           setState(prev => ({
             ...prev,
             imageUrl: imageResult.image_data,
           }));

           toast({
             title: "Image Generated!",
             description: "Your AI artwork is ready to download.",
           });
         } catch (error) {
           setState(prev => ({
             ...prev,
             error: 'Failed to load generated image',
           }));
         }
       } else {
        // Setup real-time updates
        setupWebSocket(response.job_id);

        // Start polling for status updates
        pollIntervalRef.current = setInterval(() => {
          pollJobStatus(response.job_id);
        }, 2000); // Poll every 2 seconds

        // Initial status check
        await pollJobStatus(response.job_id);

        toast({
          title: "Generation Started",
          description: "Your AI artwork is being created. This may take a few moments.",
        });
      }

    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : 'Failed to start generation';
      
      setState(prev => ({
        ...prev,
        isGenerating: false,
        error: errorMessage,
      }));

      toast({
        title: "Generation Failed",
        description: errorMessage,
        variant: "destructive",
      });
    }
  }, [pollJobStatus, setupWebSocket, toast]);

  // Reset state
  const reset = useCallback(() => {
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
    
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }

    if (state.imageUrl) {
      URL.revokeObjectURL(state.imageUrl);
    }

    setState({
      isGenerating: false,
      jobId: null,
      status: null,
      imageUrl: null,
      error: null,
      progress: 0,
      queuePosition: null,
      estimatedWaitTime: null,
    });
  }, [state.imageUrl]);

  // Download image
  const downloadImage = useCallback(async (filename?: string) => {
    if (!state.jobId) return;

    try {
      const imageBlob = await apiService.getResultImage(state.jobId, undefined, true);
      const url = URL.createObjectURL(imageBlob);
      
      const link = document.createElement('a');
      link.href = url;
      link.download = filename || `kiwiz-generated-${state.jobId}.png`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      
      URL.revokeObjectURL(url);

      toast({
        title: "Download Started",
        description: "Your image is being downloaded.",
      });
    } catch (error) {
      toast({
        title: "Download Failed",
        description: "Failed to download the image. Please try again.",
        variant: "destructive",
      });
    }
  }, [state.jobId, toast]);

  return {
    ...state,
    generateImage,
    downloadImage,
    reset,
  };
};