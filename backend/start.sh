#!/bin/bash

# Kiwiz Backend Startup Script

set -e

echo "🎨 Starting Kiwiz Backend..."

# Check if .env exists
if [ ! -f .env ]; then
    echo "⚠️  .env file not found. Copying from .env.example..."
    cp .env.example .env
    echo "📝 Please edit .env with your configuration before running again."
    exit 1
fi

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "🐍 Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "🔧 Activating virtual environment..."
source venv/bin/activate

# Install/update dependencies
echo "📦 Installing dependencies..."
pip install -r requirements.txt

# Create necessary directories
echo "📁 Creating directories..."
mkdir -p generated_images temp logs

# Check Redis connection
echo "🔍 Checking Redis connection..."
if ! redis-cli ping > /dev/null 2>&1; then
    echo "❌ Redis is not running. Please start Redis first:"
    echo "   brew services start redis  # macOS with Homebrew"
    echo "   sudo systemctl start redis # Linux"
    echo "   redis-server               # Manual start"
    exit 1
fi

echo "✅ Redis is running"

# Start the application
echo "🚀 Starting Kiwiz Backend API..."
echo "📍 API will be available at: http://localhost:8000"
echo "📊 Health check: http://localhost:8000/health"
echo "📚 API docs: http://localhost:8000/docs"
echo ""
echo "To start the worker, run in another terminal:"
echo "   cd backend && source venv/bin/activate && python queue_worker.py"
echo ""

python main.py