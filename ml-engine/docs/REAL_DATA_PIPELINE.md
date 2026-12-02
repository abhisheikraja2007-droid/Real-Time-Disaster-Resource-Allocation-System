# Real-Data Pipeline, Anti-Overfitting & Live Telemetry

## 1. Historical Datasets
- **DFSI (`DFSI.csv`)**: Zenodo record `16994648`.
- **India Flood Inventory (`India-Flood-Inventory-v1.zip`)**: Zenodo record `4742143`.
- **Open-Meteo Historical Weather (`chennai_hourly_weather_2015_2023.json`)**: `archive-api.open-meteo.com/v1/archive` (`13.0827, 80.2707`, `2015-11-01` to `2023-12-31`, `Asia/Kolkata`, ERA5 reanalysis).
- **Open-Meteo GloFAS River Discharge (`chennai_river_discharge_2015_2023.json`)**: `flood-api.open-meteo.com/v1/flood` (modelled GloFAS reanalysis grid, not direct Chennai river-gauge observation).
- **Madras OSM PBF (`Madras.osm.pbf`)**: BBBike OpenStreetMap extract for Chennai.

Command:
```powershell
python ml-engine/scripts/fetch_real_datasets.py
```

## 2. Target Hierarchy & OOD Split
- **Train:** `2015–2021`
- **Validation:** `2022`
- **OOD Test:** `2023` (Cyclone Michaung)
- Public weather/flood datasets do not contain directly observed per-zone humanitarian resource-demand counts; `real_dataset_builder.py` constructs a verified hazard-intensity target (`target_precip_60m`, `target_precip_120m`) and never fabricates resource-demand counts from rainfall or casualties.

## 3. Live Telemetry Connectors
- `ml-engine/connectors/live_feeds.py` provides async `httpx.AsyncClient` connectors for Open-Meteo current + 6h forecast, USGS 2.5+ day GeoJSON, and GDACS RSS/XML with a 5-minute TTL cache and `LIVE_REAL_TIME` / `DEGRADED_LIVE` / `SCENARIO_REPLAY` mode isolation.
- Endpoints: `GET /api/ml/live-feeds/status`, `POST /api/ml/live-feeds/sync`, `POST /api/ml/live-feeds/mode`.
