#!/bin/bash
# Daniel AI Web Server Launcher (Linux/Mac)

cd "$(dirname "$0")/../.."

# Check if virtual environment exists
if [ ! -d ".venv" ]; then
    echo "Virtual environment not found. Creating..."
    python3 -m venv .venv
fi

# Run preflight
scripts/launchers/preflight_venv.sh || { echo "Preflight failed"; exit 2; }

# Activate virtual environment
source .venv/bin/activate

# Install requirements
echo "Installing dependencies..."
pip install flask flask-cors -q

# Start backend server
echo ""
echo "🚀 Starting Daniel Backend Server..."
echo "📡 API: http://localhost:5000"
echo ""
python -m backend.runtime_layer.api_server
