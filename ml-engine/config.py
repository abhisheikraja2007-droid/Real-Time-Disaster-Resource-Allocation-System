from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ml-engine"
    app_version: str = "0.4.0"
    app_phase: int = 4
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://localhost:3000",
        "http://localhost:5000",
    ]

    h3_resolution: int = 8
    geo_center_lat: float = 13.0827
    geo_center_lng: float = 80.2707
    geo_min_lat: float = 12.9800
    geo_max_lat: float = 13.1800
    geo_min_lng: float = 80.1600
    geo_max_lng: float = 80.3200

    simulation_seed: int = 42
    base_dir: Path = Path(__file__).resolve().parent
    road_graph_path: str = "data/road_graph.pkl"
    scenario_path: str = "data/sim_scenario_01.json"

    graph_preference: str = "real_chennai"
    fallback_enabled: bool = True
    max_snap_distance_m: float = 1500.0
    matrix_cache_enabled: bool = True
    matrix_cache_max_entries: int = 100
    osm_pbf_path: str = "data/raw/geospatial/chennai_osm/southern-zone-latest.osm.pbf"

    dem_sampling_interval_m: float = 30.0
    missing_elevation_policy: str = "unknown"

    incident_radius_m: float = 500.0
    severe_blockage_threshold: float = 0.85
    minimum_risk_multiplier: float = 1.0
    maximum_risk_multiplier: float = 5.0
    weather_stale_after_sec: int = 1800
    weather_fallback_mode: str = "conservative_unknown"
    target_matrix_latency_ms: float = 50.0

    solver_time_limit_sec: int = 2
    equity_alpha: float = 1.5
    equity_lambda: float = 100.0
    vulnerability_weight: float = 1.0
    waiting_time_interval_mins: float = 30.0
    split_delivery_enabled: bool = True
    max_chunks_per_zone: int = 20
    unreachable_cost: int = 999_999
    default_max_route_time_sec: int = 7200
    chunk_size_medical: int = 10
    chunk_size_food_water: int = 50
    chunk_size_rescue: int = 10

    forecast_bucket_minutes: int = 5
    forecast_lookback_minutes: int = 120
    forecast_horizons: list[int] = [60, 120]
    forecast_quantiles: list[float] = [0.50, 0.85]
    preposition_enabled: bool = True
    preposition_advisory_only: bool = True
    preposition_min_blockage_prob: float = 0.45
    preposition_min_staging_elevation_m: float = 8.0
    preposition_source_urgency_max: float = 30.0
    target_forecast_latency_ms: float = 100.0

    @property
    def resolved_road_graph_path(self) -> Path:
        p = Path(self.road_graph_path)
        return p if p.is_absolute() else self.base_dir / p

    @property
    def resolved_scenario_path(self) -> Path:
        p = Path(self.scenario_path)
        return p if p.is_absolute() else self.base_dir / p

    @property
    def resolved_osm_pbf_path(self) -> Path:
        p = Path(self.osm_pbf_path)
        return p if p.is_absolute() else self.base_dir / p


settings = Settings()
