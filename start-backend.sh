#!/bin/bash
# Start backend only
cd "$(dirname "$0")/backend"

if [ ! -d "venv" ]; then
    python3 -m venv venv
fi

source venv/bin/activate
pip install --quiet -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
