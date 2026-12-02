from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ml-engine"
    app_version: str = "0.1.0"
    app_phase: int = 0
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

    @property
    def resolved_road_graph_path(self) -> Path:
        p = Path(self.road_graph_path)
        return p if p.is_absolute() else self.base_dir / p

    @property
    def resolved_scenario_path(self) -> Path:
        p = Path(self.scenario_path)
        return p if p.is_absolute() else self.base_dir / p


settings = Settings()
