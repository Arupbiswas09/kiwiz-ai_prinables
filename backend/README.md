# Kiwiz Backend API

Production-grade FastAPI backend for Kiwiz, an AI-powered printable generator for kids (coloring pages, tracing sheets, and drawing illustrations).

## Features

- **FastAPI** with async/await support
- **Redis-backed job queue** using RQ for background processing
- **WebSocket client** for ComfyUI integration
- **Rate limiting** to prevent GPU overuse
- **PDF generation** for combining multiple images
- **Production-ready** with Docker support
- **Comprehensive logging** and error handling
- **Health checks** and monitoring endpoints

## Architecture

```
Frontend (React) → FastAPI → Redis Queue → Worker → ComfyUI (GPU) → Generated Images
```

## Quick Start

### 1. Prerequisites

- Python 3.11+
- Redis server
- ComfyUI running on a GPU server

### 2. Installation

```bash
# Clone and navigate to backend
cd backend

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Copy environment configuration
cp .env.example .env
# Edit .env with your settings
```

### 3. Configuration

Edit `.env` file with your settings:

```env
# ComfyUI Configuration
COMFYUI_WS_URL=ws://your-gpu-server:8188/ws
COMFYUI_API_URL=http://your-gpu-server:8188

# Redis Configuration
REDIS_URL=redis://localhost:6379/0

# Other settings...
```

### 4. Run with Docker (Recommended)

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

### 5. Run Manually

```bash
# Start Redis (if not using Docker)
redis-server

# Start the API server
python main.py

# Start worker (in another terminal)
python queue_worker.py
```

## API Endpoints

### Core Endpoints

- `POST /generate` - Submit image generation request
- `GET /status/{job_id}` - Check job status
- `GET /result/{job_id}` - Get generated image
- `POST /pdf` - Create PDF from multiple images

### Monitoring

- `GET /health` - Health check with system status
- `GET /queue/stats` - Queue statistics
- `GET /` - Basic API info

## API Usage Examples

### Generate Image

```bash
curl -X POST "http://localhost:8000/generate" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "cute dinosaur",
    "generation_type": "coloring"
  }'
```

Response:
```json
{
  "job_id": "abc123",
  "status": "queued",
  "message": "Image generation job has been queued"
}
```

### Check Status

```bash
curl "http://localhost:8000/status/abc123"
```

Response:
```json
{
  "job_id": "abc123",
  "status": "completed",
  "result_url": "/result/abc123",
  "created_at": "2024-01-01T12:00:00",
  "started_at": "2024-01-01T12:00:05",
  "ended_at": "2024-01-01T12:00:30"
}
```

### Get Result

```bash
# Get as base64
curl "http://localhost:8000/result/abc123"

# Download file
curl "http://localhost:8000/result/abc123?download=true" -o image.png
```

### Create PDF

```bash
curl -X POST "http://localhost:8000/pdf" \
  -H "Content-Type: application/json" \
  -d '{
    "job_ids": ["abc123", "def456"],
    "title": "My Coloring Book"
  }' \
  -o coloring_book.pdf
```

## Generation Types

- **coloring**: Black and white line art for coloring
- **tracing**: Dotted lines and simple shapes for tracing practice
- **drawing**: Colorful illustrations for inspiration

## Configuration Options

| Variable | Default | Description |
|----------|---------|-------------|
| `HOST` | `0.0.0.0` | API server host |
| `PORT` | `8000` | API server port |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |
| `COMFYUI_WS_URL` | `ws://localhost:8188/ws` | ComfyUI WebSocket URL |
| `COMFYUI_API_URL` | `http://localhost:8188` | ComfyUI API URL |
| `MAX_CONCURRENT_JOBS` | `6` | Maximum concurrent generation jobs |
| `JOB_TIMEOUT` | `300` | Job timeout in seconds |
| `OUTPUT_DIR` | `./generated_images` | Directory for generated images |

## Rate Limiting

- **Concurrent jobs**: 6 simultaneous generations
- **Per user**: 50 requests per hour (freemium)
- **Global**: Configurable via `MAX_CONCURRENT_JOBS`

## Monitoring and Logging

### Health Check

```bash
curl http://localhost:8000/health
```

Response includes:
- Redis connection status
- Queue size
- System load

### Logs

- Application logs: `kiwiz_backend.log`
- Docker logs: `docker-compose logs`
- Structured logging with timestamps

### Queue Statistics

```bash
curl http://localhost:8000/queue/stats
```

## Production Deployment

### Environment Variables

Set these in production:

```env
DEBUG=False
SECRET_KEY=your-production-secret-key
REDIS_URL=redis://your-redis-server:6379/0
COMFYUI_WS_URL=ws://your-gpu-server:8188/ws
ALLOWED_ORIGINS=https://your-frontend-domain.com
```

### Scaling

- **Horizontal scaling**: Run multiple worker instances
- **Load balancing**: Use nginx or similar
- **Redis clustering**: For high availability
- **GPU scaling**: Multiple ComfyUI instances

### Security

- Change `SECRET_KEY` in production
- Use HTTPS in production
- Configure proper CORS origins
- Implement authentication if needed
- Monitor rate limits and usage

## Troubleshooting

### Common Issues

1. **Redis connection failed**
   ```bash
   # Check Redis is running
   redis-cli ping
   ```

2. **ComfyUI connection failed**
   ```bash
   # Test WebSocket connection
   curl http://your-comfyui-server:8188/system_stats
   ```

3. **Worker not processing jobs**
   ```bash
   # Check worker logs
   docker-compose logs kiwiz-worker
   ```

4. **Images not generating**
   - Check ComfyUI server status
   - Verify workflow configuration
   - Check worker error logs

### Debug Mode

Enable debug mode for development:

```env
DEBUG=True
LOG_LEVEL=DEBUG
```

## Development

### Project Structure

```
backend/
├── main.py              # FastAPI application
├── queue_worker.py      # Background worker
├── ws_client.py         # ComfyUI WebSocket client
├── models/
│   ├── __init__.py
│   └── schemas.py       # Pydantic models
├── utils/
│   ├── __init__.py
│   ├── config.py        # Configuration
│   ├── logger.py        # Logging setup
│   ├── rate_limiter.py  # Rate limiting
│   └── pdf_generator.py # PDF creation
├── requirements.txt     # Dependencies
├── Dockerfile          # Container definition
├── docker-compose.yml  # Multi-service setup
└── .env.example        # Configuration template
```

### Testing

```bash
# Install test dependencies
pip install pytest pytest-asyncio

# Run tests
pytest

# Run with coverage
pytest --cov=.
```

### Code Quality

```bash
# Format code
black .

# Lint code
flake8 .

# Type checking
mypy .
```

## License

This project is part of the Kiwiz application suite.

## Support

For issues and questions:
1. Check the troubleshooting section
2. Review application logs
3. Test individual components
4. Check ComfyUI server status