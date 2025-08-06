/**
 * API service for Kiwiz backend communication
 */

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export interface GenerationRequest {
  prompt: string;
  generation_type: 'coloring' | 'tracing' | 'drawing';
  batch_size?: number;
  style_preferences?: Record<string, unknown>;
}

export interface GenerationResponse {
  job_id: string;
  status: string;
  message: string;
}

export interface JobStatus {
  job_id: string;
  status: 'queued' | 'processing' | 'completed' | 'failed';
  progress?: number;
  message?: string;
  result?: unknown;
  created_at: string;
  updated_at: string;
  estimated_completion?: string;
  position_in_queue?: number;
}

export interface QueueStats {
  total_jobs: number;
  processing_jobs: number;
  queued_jobs: number;
  average_wait_time: number;
}

class ApiService {
  private baseUrl: string;

  constructor(baseUrl: string = API_BASE_URL) {
    this.baseUrl = baseUrl;
  }

  private async request<T>(
    endpoint: string,
    options: RequestInit = {}
  ): Promise<T> {
    const url = `${this.baseUrl}${endpoint}`;
    
    const config: RequestInit = {
      headers: {
        'Content-Type': 'application/json',
        ...options.headers,
      },
      ...options,
    };

    try {
      const response = await fetch(url, config);
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
      }

      return await response.json();
    } catch (error) {
      console.error(`API request failed: ${endpoint}`, error);
      throw error;
    }
  }

  // Generate image
  async generateImage(request: GenerationRequest): Promise<GenerationResponse> {
    return this.request<GenerationResponse>('/generate', {
      method: 'POST',
      body: JSON.stringify(request),
    });
  }

  // Get job status
  async getJobStatus(jobId: string): Promise<JobStatus> {
    return this.request<JobStatus>(`/status/${jobId}`);
  }

  // Get generated image
  async getResultImage(jobId: string, index?: number, download: boolean = false): Promise<Blob> {
    const params = new URLSearchParams();
    if (index !== undefined) params.append('index', index.toString());
    if (download) params.append('download', 'true');
    
    const url = `${this.baseUrl}/result/${jobId}?${params.toString()}`;
    
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`Failed to get image: ${response.status}`);
    }
    
    return response.blob();
  }

  // Get queue statistics
  async getQueueStats(): Promise<QueueStats> {
    return this.request<QueueStats>('/queue/stats');
  }

  // Health check
  async healthCheck(): Promise<{ status: string; timestamp: string }> {
    return this.request<{ status: string; timestamp: string }>('/health');
  }

  // Create WebSocket connection for real-time updates
  createWebSocket(onMessage?: (data: unknown) => void): WebSocket {
    const wsUrl = this.baseUrl.replace('http', 'ws') + '/ws';
    const ws = new WebSocket(wsUrl);
    
    ws.onopen = () => {
      console.log('WebSocket connected');
    };
    
    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        onMessage?.(data);
      } catch (error) {
        console.error('Failed to parse WebSocket message:', error);
      }
    };
    
    ws.onerror = (error) => {
      console.error('WebSocket error:', error);
    };
    
    ws.onclose = () => {
      console.log('WebSocket disconnected');
    };
    
    return ws;
  }

  // Test endpoints for development
  async testGenerateImage(request: GenerationRequest): Promise<GenerationResponse> {
    const response = await fetch(`${this.baseUrl}/test-generate`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(request),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return response.json();
  }

  async getTestJobStatus(jobId: string): Promise<JobStatus> {
    const response = await fetch(`${this.baseUrl}/test-status/${jobId}`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return response.json();
  }

  async getTestResultImage(jobId: string): Promise<unknown> {
    const response = await fetch(`${this.baseUrl}/test-result/${jobId}`);
    
    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    return response.json();
  }
}

export const apiService = new ApiService();
export default apiService;