# Real-Time Disaster Resource Allocation System (Phase 0)

Three-tier disaster-response intelligence and resource-dispatch platform:

- **Frontend (`frontend/`)**: React 19 + TypeScript + Vite + React-Leaflet + Socket.IO Client + Zustand + Zod (`http://127.0.0.1:5173`)
- **Backend (`backend/`)**: Node.js + Express + Socket.IO + Axios + Zod (`http://127.0.0.1:5000`)
- **ML Engine (`ml-engine/`)**: Python 3.11 + FastAPI + Pydantic v2 + Uber H3 + NetworkX + Deterministic Crisis Simulator (`http://127.0.0.1:8000`)

## Prerequisites
- Python 3.11+ (`uv` recommended)
- Node.js 20+ (verified on v24.11.1)

## Startup Order & Commands (Windows PowerShell)

### 1. Python ML Engine (Port 8000)
```powershell
cd ml-engine
uv venv .venv --python 3.11
.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
python crisis_sim.py
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```
- Health: `http://127.0.0.1:8000/health`
- Swagger: `http://127.0.0.1:8000/docs`

### 2. Node.js Backend (Port 5000)
```powershell
cd backend
npm install
npm run dev
```
- Health: `http://127.0.0.1:5000/health`

### 3. React Frontend (Port 5173)
```powershell
cd frontend
npm run dev
```
- UI: `http://127.0.0.1:5173`

## Automated Tests
```powershell
# Python ML Engine (14 tests)
cd ml-engine
.\.venv\Scripts\python.exe -m pytest -v

# Node Backend + Live ML Integration (2 tests)
cd ..\backend
npm test

# Frontend Production Build
cd ..\frontend
npm run build
```
