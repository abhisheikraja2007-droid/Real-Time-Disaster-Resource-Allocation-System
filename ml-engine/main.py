from contextlib import asynccontextmanager
import logging
import sys

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.benchmark import router as benchmark_router
from api.forecast import router as forecast_router
from api.live_feeds import router as live_feeds_router
from api.optimize import router as optimize_router
from api.overrides import router as overrides_router
from api.road_events import router as road_events_router
from api.triage import router as triage_router
from config import settings
from dependencies import get_engine_state, init_engine_state
from schemas import HealthResponse


def configure_logging() -> logging.Logger:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        stream=sys.stdout,
    )
    return logging.getLogger("ml_engine")


logger = configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    state = init_engine_state()
    logger.info(
        "ML Engine initialized | nodes=%d edges=%d h3_res=%d",
        state.road_graph.number_of_nodes(),
        state.road_graph.number_of_edges(),
        settings.h3_resolution,
    )
    yield
    logger.info("ML Engine shutting down")


app = FastAPI(
    title="Disaster Resource Allocation ML Engine",
    version=settings.app_version,
    description="Phase 0 Geospatial, Simulation, and Mock Intelligence Microservice",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    logger.warning("Request validation error: %s", exc.errors())
    return JSONResponse(
        status_code=422,
        content={"success": False, "error": "validation_error", "details": jsonable_encoder(exc.errors())},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error in ML Engine: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"success": False, "error": "internal_server_error", "message": str(exc)},
    )


@app.get("/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    return HealthResponse(
        status="healthy",
        service=settings.app_name,
        version=settings.app_version,
        phase=4,
    )


@app.get("/api/ml/model-status", tags=["diagnostics"])
def model_status() -> dict[str, object]:
    state = get_engine_state()
    status = state.nlp_manager.get_status()
    status["urgency_model_loaded"] = state.urgency_scorer.loaded
    status["urgency_model_version"] = state.urgency_scorer.model_version
    return status


app.include_router(triage_router)
app.include_router(optimize_router)
app.include_router(road_events_router)
app.include_router(forecast_router)
app.include_router(live_feeds_router)
app.include_router(overrides_router)
app.include_router(benchmark_router)
