# Kiwiz Website - Comprehensive Technical Documentation

## Project Overview

Kiwiz is an AI-powered educational platform designed for children, parents, and teachers. It provides safe, engaging content generation tools including AI image generation, printable learning materials, and creative activities. The platform features a child-friendly interface with robust content safety measures.

## Architecture Overview

The project follows a modern full-stack architecture:
- **Frontend**: React + TypeScript + Vite
- **Backend**: FastAPI + Python
- **Database**: Redis (for caching and queuing)
- **AI Integration**: ComfyUI for image generation
- **Queue System**: RQ (Redis Queue) for background processing

## Backend Architecture

### Core Files

#### 1. `main.py` - Application Entry Point
**Purpose**: FastAPI application setup and main API endpoints
**Key Features**:
- FastAPI app initialization with CORS middleware
- WebSocket endpoint for real-time updates (`/ws/{connection_id}`)
- Image generation endpoint (`/generate`)
- Job status tracking (`/status/{job_id}`, `/result/{job_id}`)
- PDF creation endpoint (`/create-pdf`)
- Queue statistics (`/queue-stats`)
- Test endpoints for development (`/test-generate`, `/test-status/{job_id}`, `/test-result/{job_id}`)
- Health check endpoint (`/health`)

**Dependencies**: FastAPI, Redis, WebSocket management, content safety, authentication

#### 2. `config.py` - Configuration Management
**Purpose**: Centralized configuration using environment variables
**Settings Include**:
- API host/port configuration
- CORS origins
- Redis connection settings
- ComfyUI WebSocket and API URLs
- Job processing limits (concurrency, timeout)
- File storage directories
- Rate limiting parameters
- Security settings (secret key)
- Workflow template paths

#### 3. `schemas.py` - Data Models
**Purpose**: Pydantic models for API request/response validation
**Key Models**:
- `GenerationRequest`: Image generation parameters with content validation
- `GenerationResponse`: API response structure
- `JobStatus`: Job progress tracking with detailed status information
- `ComfyUIRequest`: ComfyUI-specific request formatting
- `WebSocketMessage`: Real-time communication structure
- `ContentSafetyResult`: Content moderation results

#### 4. `queue_worker.py` - Background Processing
**Purpose**: RQ worker for handling image generation tasks
**Key Functions**:
- `generate_image()`: Main image generation logic
- `process_batch()`: Batch processing for multiple images
- `save_image()`: Image storage and optimization
- `create_thumbnail()`: Thumbnail generation
- `cleanup_old_images()`: Storage management
- `run_worker()`: Worker process initialization

#### 5. `mock_comfyui.py` - Development Mock Service
**Purpose**: Simulates ComfyUI API for testing without actual AI service
**Features**:
- Mock prompt queuing
- Simulated processing delays
- Fake image generation
- WebSocket simulation
- Development-friendly responses

### Services Layer

#### 1. `websocket_service.py` - Real-time Communication
**Purpose**: Manages WebSocket connections for live updates
**Key Features**:
- Connection management with user mapping
- Personal and broadcast messaging
- Job status updates
- Queue statistics broadcasting
- System health monitoring
- Automatic cleanup of inactive connections

#### 2. `auth_service.py` - Authentication & User Management
**Purpose**: Handles user registration, authentication, and session management
**Key Features**:
- User registration with age verification
- JWT token-based authentication
- Session management with Redis
- Usage tracking and limits
- Role-based access control (Free, Premium, Admin)
- Password hashing and verification

#### 3. `content_safety_service.py` - Content Moderation
**Purpose**: Ensures child-safe content generation
**Key Features**:
- Prompt safety checking with forbidden word detection
- Pattern matching for inappropriate content
- Violence and adult theme detection
- Safe alternative suggestions
- Image content analysis
- User safety history tracking
- Content reporting system

#### 4. `gallery_service.py` - Gallery & Content Management
**Purpose**: Manages user galleries and explore page content
**Key Features**:
- Public gallery with filtering and pagination
- User personal galleries
- Content categorization and tagging
- Like and download tracking
- Featured content management
- Thumbnail generation
- Gallery statistics and analytics

### Models Layer

The models directory contains data structures for:
- User management (`user.py`)
- Gallery items (`gallery.py`)
- API schemas (`schemas.py`)

### Utilities

#### `logger.py` - Structured Logging
- Centralized logging configuration
- Structured log formatting
- Different log levels for development/production

#### `config.py` - Environment Configuration
- Environment variable management
- Default value handling
- Type validation

## Frontend Architecture

### Core Structure

#### 1. `App.tsx` - Application Root
**Purpose**: Main application component with routing
**Features**:
- React Router setup for navigation
- QueryClient provider for API state management
- Tooltip provider for UI enhancements
- Route definitions for all pages

#### 2. `main.tsx` - Application Entry Point
**Purpose**: React application initialization
**Features**:
- React DOM rendering
- Global CSS imports
- Application mounting

### Pages

#### 1. `Home.tsx` - Landing Page
**Purpose**: Marketing and introduction page
**Features**:
- Hero section with call-to-action
- Feature highlights (AI generation, printables, creative play)
- Parent benefits section
- Responsive design with modern UI

#### 2. `Dashboard.tsx` - Main Application Interface
**Purpose**: Primary user interface for image generation
**Features**:
- Generation type selector (Coloring, Drawing, Tracing)
- Prompt input with validation
- Real-time generation progress
- Image preview and download
- Error handling and user feedback
- Printables library section
- User artwork gallery

#### 3. `Explore.tsx` - Public Gallery
**Purpose**: Browse community-generated content
**Features**:
- Search and filter functionality
- Category-based browsing
- Grid layout for artwork display
- Download and interaction options

### Components

#### 1. `Navigation.tsx` - Site Navigation
**Purpose**: Main navigation component
**Features**:
- Responsive navigation bar
- Active route highlighting
- Mobile menu support
- Brand logo and identity

### Hooks

#### 1. `useImageGeneration.ts` - Image Generation Logic
**Purpose**: Manages image generation state and API communication
**Features**:
- Generation state management
- WebSocket integration for real-time updates
- Polling for job status
- Error handling and retry logic
- Progress tracking
- Image download functionality

### Services

#### 1. `api.ts` - API Communication
**Purpose**: Centralized API service for backend communication
**Features**:
- RESTful API methods
- WebSocket connection management
- Error handling and response parsing
- Type-safe API calls
- Development/production endpoint switching

## Data Flow

### Image Generation Flow
1. User enters prompt in Dashboard
2. Frontend validates input and calls API
3. Backend performs content safety check
4. If safe, job is queued in Redis
5. Worker processes job with ComfyUI
6. Real-time updates sent via WebSocket
7. Generated image stored and returned
8. Frontend displays result with download option

### Authentication Flow
1. User registers/logs in
2. Backend validates credentials
3. JWT token generated and stored
4. Token included in subsequent API calls
5. Backend validates token for protected routes
6. User session managed in Redis

### Content Safety Flow
1. User input captured
2. Content safety service analyzes prompt
3. Forbidden words and patterns checked
4. Safe alternatives suggested if needed
5. Only safe content proceeds to generation

## Current Implementation Status

### ✅ Completed Features

#### Backend
- ✅ FastAPI application setup with CORS
- ✅ Redis integration for caching and queuing
- ✅ WebSocket service for real-time updates
- ✅ Content safety service with comprehensive filtering
- ✅ Authentication service with JWT tokens
- ✅ Gallery service with full CRUD operations
- ✅ Queue worker for background processing
- ✅ Mock ComfyUI service for development
- ✅ Comprehensive error handling and logging
- ✅ API documentation with Pydantic models

#### Frontend
- ✅ React + TypeScript + Vite setup
- ✅ Modern UI with Tailwind CSS and Radix components
- ✅ Responsive navigation and routing
- ✅ Dashboard with image generation interface
- ✅ Real-time progress updates via WebSocket
- ✅ Image preview and download functionality
- ✅ Explore page with gallery browsing
- ✅ Error handling and user feedback
- ✅ API service with type safety

### 🚧 Partially Implemented

#### Backend
- 🚧 ComfyUI integration (mock service exists, real integration pending)
- 🚧 Database models (Redis used, SQL models defined but not connected)
- 🚧 File upload service (structure exists, needs completion)
- 🚧 Email notifications (auth service ready, email sending not implemented)

#### Frontend
- 🚧 User authentication UI (API ready, forms not implemented)
- 🚧 Gallery filtering and search (UI exists, backend integration needed)
- 🚧 User profile management (backend ready, UI pending)
- 🚧 Billing/subscription pages (routes exist, implementation pending)

### ❌ Pending Implementation

#### Critical Features
- ❌ User registration and login forms
- ❌ Real ComfyUI integration and configuration
- ❌ Payment processing integration
- ❌ Email notification system
- ❌ Advanced image editing tools
- ❌ Social features (sharing, comments)
- ❌ Admin dashboard for content moderation
- ❌ Analytics and reporting
- ❌ Mobile app development

#### Infrastructure
- ❌ Production deployment configuration
- ❌ CI/CD pipeline setup
- ❌ Database migration scripts
- ❌ Monitoring and alerting
- ❌ Backup and recovery procedures
- ❌ Load balancing configuration
- ❌ CDN setup for image delivery

## Technical Requirements

### Development Environment
- Node.js 18+ for frontend
- Python 3.9+ for backend
- Redis server for caching/queuing
- ComfyUI installation for AI generation

### Production Requirements
- Docker containers for deployment
- Redis cluster for scalability
- File storage solution (AWS S3 or similar)
- Load balancer for high availability
- SSL certificates for security
- Monitoring tools (Prometheus, Grafana)

### Dependencies

#### Backend (`requirements.txt`)
```
fastapi>=0.104.1
uvicorn[standard]>=0.24.0
pydantic>=2.5.0
redis>=5.0.1
rq>=1.15.1
websockets>=12.0
Pillow>=10.1.0
reportlab>=4.0.7
python-dotenv>=1.0.0
structlog>=23.2.0
httpx>=0.25.2
aiofiles>=23.2.1
python-dateutil>=2.8.2
orjson>=3.9.10
cryptography>=41.0.8
passlib[bcrypt]>=1.7.4
PyJWT>=2.8.0
email-validator>=2.1.0
sqlalchemy>=2.0.23
alembic>=1.13.1
openai>=1.3.7
```

#### Frontend (`package.json`)
```json
{
  "dependencies": {
    "@radix-ui/react-*": "Various UI components",
    "@tanstack/react-query": "^5.17.1",
    "react": "^18.2.0",
    "react-dom": "^18.2.0",
    "react-router-dom": "^6.20.1",
    "react-hook-form": "^7.48.2",
    "zod": "^3.22.4"
  }
}
```

## Security Considerations

### Content Safety
- Multi-layer content filtering
- Forbidden word detection
- Pattern matching for inappropriate content
- Safe alternative suggestions
- User content history tracking

### Authentication
- JWT token-based authentication
- Password hashing with bcrypt
- Session management in Redis
- Role-based access control

### API Security
- CORS configuration
- Rate limiting
- Input validation with Pydantic
- Error message sanitization

## Performance Optimizations

### Backend
- Redis caching for frequently accessed data
- Background job processing with RQ
- Image optimization and thumbnail generation
- Connection pooling for database access

### Frontend
- React Query for API state management
- Lazy loading for images
- Component memoization
- Bundle optimization with Vite

## Deployment Strategy

### Development
- Local development with mock services
- Hot reloading for both frontend and backend
- Docker Compose for service orchestration

### Production
- Containerized deployment with Docker
- Kubernetes for orchestration
- Redis cluster for scalability
- CDN for static asset delivery
- Load balancing for high availability

## Monitoring and Logging

### Backend Logging
- Structured logging with structlog
- Different log levels for environments
- Error tracking and alerting
- Performance monitoring

### Frontend Monitoring
- Error boundary implementation
- User interaction tracking
- Performance metrics
- Real-time error reporting

## Future Enhancements

### Short Term (1-3 months)
1. Complete user authentication UI
2. Integrate real ComfyUI service
3. Implement payment processing
4. Add advanced filtering to gallery
5. Create admin dashboard

### Medium Term (3-6 months)
1. Mobile application development
2. Advanced image editing tools
3. Social features and sharing
4. Analytics dashboard
5. Multi-language support

### Long Term (6+ months)
1. AI model fine-tuning for children's content
2. Augmented reality features
3. Educational curriculum integration
4. Teacher dashboard and classroom tools
5. Advanced personalization algorithms

## Conclusion

The Kiwiz Website project represents a comprehensive, modern web application with a strong foundation in both backend and frontend technologies. The architecture is designed for scalability, security, and maintainability, with particular attention to child safety and educational value.

The current implementation provides a solid base with core functionality in place, while the modular design allows for incremental feature additions and improvements. The project is well-positioned for production deployment with appropriate infrastructure setup and completion of pending features.