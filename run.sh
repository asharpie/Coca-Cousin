#!/bin/bash
# ═══════════════════════════════════════════════════════════════
#  Coca-Cola World Cup AI Command Center — Quick Start Script
# ═══════════════════════════════════════════════════════════════

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo ""
echo -e "${RED}╔══════════════════════════════════════════════════════════╗${NC}"
echo -e "${RED}║${NC}  ${RED}COCA-COLA${NC} WORLD CUP AI COMMAND CENTER                 ${RED}║${NC}"
echo -e "${RED}║${NC}  FIFA World Cup 2026™ Brand Protection Platform          ${RED}║${NC}"
echo -e "${RED}╚══════════════════════════════════════════════════════════╝${NC}"
echo ""

# ── Check prerequisites ──────────────────────────────────────
echo -e "${BLUE}[1/4]${NC} Checking prerequisites..."

if ! command -v python3 &> /dev/null; then
    echo -e "${RED}ERROR: Python 3 is required but not installed.${NC}"
    echo "  Install it from https://python.org or via brew: brew install python3"
    exit 1
fi

if ! command -v node &> /dev/null; then
    echo -e "${RED}ERROR: Node.js is required but not installed.${NC}"
    echo "  Install it from https://nodejs.org or via brew: brew install node"
    exit 1
fi

echo -e "  ${GREEN}✓${NC} Python $(python3 --version 2>&1 | awk '{print $2}')"
echo -e "  ${GREEN}✓${NC} Node $(node --version)"
echo ""

# ── Install backend dependencies ─────────────────────────────
echo -e "${BLUE}[2/4]${NC} Installing backend dependencies..."
cd backend

if [ ! -d "venv" ]; then
    python3 -m venv venv
    echo -e "  ${GREEN}✓${NC} Virtual environment created"
fi

source venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt 2>&1 | tail -1
echo -e "  ${GREEN}✓${NC} Backend dependencies installed"

cd ..
echo ""

# ── Install frontend dependencies ────────────────────────────
echo -e "${BLUE}[3/4]${NC} Installing frontend dependencies..."
cd frontend
npm install --silent 2>&1 | tail -1
echo -e "  ${GREEN}✓${NC} Frontend dependencies installed"
cd ..
echo ""

# ── Start servers ────────────────────────────────────────────
echo -e "${BLUE}[4/4]${NC} Starting servers..."
echo ""

# Start backend
cd backend
source venv/bin/activate
echo -e "  ${YELLOW}→${NC} Starting FastAPI backend on ${GREEN}http://localhost:8000${NC}"
uvicorn main:app --reload --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!
cd ..

# Wait for backend
sleep 2

# Start frontend
cd frontend
echo -e "  ${YELLOW}→${NC} Starting React frontend on ${GREEN}http://localhost:5173${NC}"
npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo -e "${GREEN}═══════════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}  ✓ Command Center is running!${NC}"
echo ""
echo -e "  ${BLUE}Frontend:${NC}  http://localhost:5173"
echo -e "  ${BLUE}Backend:${NC}   http://localhost:8000"
echo -e "  ${BLUE}API Docs:${NC}  http://localhost:8000/docs"
echo ""
echo -e "  Press ${YELLOW}Ctrl+C${NC} to stop both servers."
echo -e "${GREEN}═══════════════════════════════════════════════════════════${NC}"
echo ""

# Trap Ctrl+C to kill both processes
cleanup() {
    echo ""
    echo -e "${YELLOW}Shutting down servers...${NC}"
    kill $BACKEND_PID 2>/dev/null
    kill $FRONTEND_PID 2>/dev/null
    echo -e "${GREEN}Done.${NC}"
    exit 0
}

trap cleanup SIGINT SIGTERM

# Wait for either process to exit
wait
