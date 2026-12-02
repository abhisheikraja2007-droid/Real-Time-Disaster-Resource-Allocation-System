# Disaster Resource Allocation — ML Engine (Phase 0)

FastAPI microservice providing H3 spatial indexing, NetworkX road graph routing, deterministic 60-minute crisis simulation, and Phase 0 mock triage/optimization/road-event interfaces.

## Requirements
- Python 3.11+
- `uv` (or `pip`)

## Setup & Run (Windows PowerShell)
```powershell
cd ml-engine
uv venv .venv --python 3.11
.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt
python crisis_sim.py
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

## Endpoints
- Health Check: `http://127.0.0.1:8000/health`
- Swagger Docs: `http://127.0.0.1:8000/docs`
- `POST /api/ml/triage`
- `POST /api/ml/optimize`
- `POST /api/ml/road-event`

## Geographic Bounding Box
- Region: Chennai Urban & Peri-Urban, India
- Center: `13.0827, 80.2707`
- Bounds: `lat [12.9800, 13.1800]`, `lng [80.1600, 80.3200]`
- H3 Resolution: `8`

## Tests
```powershell
cd ml-engine
.venv\Scripts\python.exe -m pytest -v
```
