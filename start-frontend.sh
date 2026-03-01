#!/bin/bash
# Start frontend only
cd "$(dirname "$0")/frontend"
npm install --silent
npm run dev
