import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Literal, Optional
import xml.etree.ElementTree as ET

import httpx
from pydantic import BaseModel

from config import settings
from models.road_risk_model import WeatherObservation
from road_graph import haversine_meters

logger = logging.getLogger("ml_engine.live_feeds")

OPEN_METEO_LIVE_URL = "https://api.open-meteo.com/v1/forecast"
USGS_EQ_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson"
GDACS_RSS_URL = "https://www.gdacs.org/xml/rss.xml"

FeedMode = Literal["LIVE_REAL_TIME", "SCENARIO_REPLAY", "DEGRADED_LIVE"]


class ExternalHazardEvent(BaseModel):
    event_id: str
    source: str
    hazard_type: str
    observed_at: datetime
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    severity: Optional[str] = None
    source_url: str
    confidence: Optional[float] = None
    provenance: str


@dataclass
class SourceCache:
    source_name: str
    ttl_seconds: int = 300
    last_successful_fetch: Optional[datetime] = None
    last_attempted_fetch: Optional[datetime] = None
    cache_created_at: Optional[datetime] = None
    cache_expires_at: Optional[datetime] = None
    last_error: Optional[str] = None
    data: Any = None

    def is_stale(self, now: datetime | None = None) -> bool:
        ref = now or datetime.now(timezone.utc)
        if self.cache_expires_at is None or self.data is None:
            return True
        return ref >= self.cache_expires_at

    def cache_age_seconds(self, now: datetime | None = None) -> Optional[float]:
        if self.last_successful_fetch is None:
            return None
        ref = now or datetime.now(timezone.utc)
        return round(max(0.0, (ref - self.last_successful_fetch).total_seconds()), 1)

    def to_status(self, now: datetime | None = None) -> dict[str, Any]:
        stale = self.is_stale(now)
        status = "healthy" if (self.data is not None and not stale and self.last_error is None) else (
            "degraded" if self.data is not None else "unavailable"
        )
        return {
            "status": status,
            "last_successful_fetch": self.last_successful_fetch.isoformat() if self.last_successful_fetch else None,
            "last_attempted_fetch": self.last_attempted_fetch.isoformat() if self.last_attempted_fetch else None,
            "cache_age_seconds": self.cache_age_seconds(now),
            "is_stale": stale,
            "last_error": self.last_error,
        }


class LiveFeedManager:
    def __init__(self, ttl_seconds: int = 300, eq_radius_km: float = 500.0) -> None:
        self.ttl_seconds = ttl_seconds
        self.eq_radius_km = eq_radius_km
        self.active_mode: FeedMode = "LIVE_REAL_TIME"
        self.fallback_reason: Optional[str] = None
        self.caches: dict[str, SourceCache] = {
            "weather": SourceCache("weather", ttl_seconds=ttl_seconds),
            "earthquake": SourceCache("earthquake", ttl_seconds=ttl_seconds),
            "gdacs": SourceCache("gdacs", ttl_seconds=ttl_seconds),
        }
        self._sync_lock = asyncio.Lock()

    def set_mode(self, mode: FeedMode, reason: str | None = None) -> None:
        self.active_mode = mode
        self.fallback_reason = reason
        logger.info("LiveFeedManager mode changed to %s (reason=%s)", mode, reason)

    async def _fetch_with_retry(self, client: httpx.AsyncClient, url: str, params: dict[str, Any] | None = None) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(1, 4):
            try:
                resp = await client.get(url, params=params, timeout=10.0)
                resp.raise_for_status()
                return resp
            except Exception as exc:
                last_exc = exc
                if attempt < 3:
                    await asyncio.sleep(0.5 * attempt)
        raise RuntimeError(f"Request failed for {url}: {last_exc}")

    async def _sync_weather(self, client: httpx.AsyncClient) -> dict[str, Any]:
        cache = self.caches["weather"]
        now = datetime.now(timezone.utc)
        cache.last_attempted_fetch = now
        try:
            resp = await self._fetch_with_retry(
                client,
                OPEN_METEO_LIVE_URL,
                params={
                    "latitude": settings.geo_center_lat,
                    "longitude": settings.geo_center_lng,
                    "current": "precipitation,rain,temperature_2m,relative_humidity_2m,wind_speed_10m",
                    "hourly": "precipitation,rain",
                    "forecast_hours": 6,
                    "timezone": "UTC",
                },
            )
            data = resp.json()
            cur = data.get("current", {})
            hourly = data.get("hourly", {})
            prec_arr = [float(x or 0.0) for x in hourly.get("precipitation", [])[:6]]
            rain_rate = float(cur.get("precipitation", cur.get("rain", 0.0)) or 0.0)
            rain_3h = round(sum(prec_arr[:3]), 2)
            rain_6h = round(sum(prec_arr[:6]), 2)

            payload = {
                "provenance": "REAL_OBSERVATION_OPEN_METEO",
                "observed_at": now.isoformat(),
                "rainfall_rate_mm_hr": rain_rate,
                "forecast_rainfall_3h_mm": rain_3h,
                "forecast_rainfall_6h_mm": rain_6h,
                "temperature_2m": cur.get("temperature_2m"),
                "relative_humidity_2m": cur.get("relative_humidity_2m"),
                "wind_speed_10m": cur.get("wind_speed_10m"),
            }
            cache.data = payload
            cache.last_successful_fetch = now
            cache.cache_created_at = now
            cache.cache_expires_at = now + timedelta(seconds=self.ttl_seconds)
            cache.last_error = None
            return {"success": True, "data": payload}
        except Exception as exc:
            cache.last_error = str(exc)
            return {"success": False, "error": str(exc)}

    async def _sync_earthquakes(self, client: httpx.AsyncClient) -> dict[str, Any]:
        cache = self.caches["earthquake"]
        now = datetime.now(timezone.utc)
        cache.last_attempted_fetch = now
        try:
            resp = await self._fetch_with_retry(client, USGS_EQ_URL)
            geo = resp.json()
            if geo.get("type") != "FeatureCollection":
                raise ValueError("Invalid USGS GeoJSON structure")
            events: list[dict[str, Any]] = []
            seen_ids: set[str] = set()
            for feat in geo.get("features", []):
                eid = str(feat.get("id", ""))
                if not eid or eid in seen_ids:
                    continue
                coords = feat.get("geometry", {}).get("coordinates", [])
                if len(coords) < 2:
                    continue
                lng, lat = float(coords[0]), float(coords[1])
                if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
                    continue
                dist_km = haversine_meters(settings.geo_center_lat, settings.geo_center_lng, lat, lng) / 1000.0
                if dist_km > self.eq_radius_km:
                    continue
                props = feat.get("properties", {})
                ts_ms = props.get("time")
                obs_dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc) if ts_ms else now
                if obs_dt > now + timedelta(minutes=5):
                    continue
                seen_ids.add(eid)
                events.append(
                    ExternalHazardEvent(
                        event_id=eid,
                        source="usgs_earthquake",
                        hazard_type="earthquake",
                        observed_at=obs_dt,
                        latitude=lat,
                        longitude=lng,
                        severity=f"M{props.get('mag', 'unknown')}",
                        source_url=str(props.get("url", USGS_EQ_URL)),
                        confidence=0.95,
                        provenance="EXTERNAL_HAZARD_ALERT",
                    ).model_dump(mode="json")
                )
            cache.data = events
            cache.last_successful_fetch = now
            cache.cache_created_at = now
            cache.cache_expires_at = now + timedelta(seconds=self.ttl_seconds)
            cache.last_error = None
            return {"success": True, "count": len(events), "events": events}
        except Exception as exc:
            cache.last_error = str(exc)
            return {"success": False, "error": str(exc)}

    async def _sync_gdacs(self, client: httpx.AsyncClient) -> dict[str, Any]:
        cache = self.caches["gdacs"]
        now = datetime.now(timezone.utc)
        cache.last_attempted_fetch = now
        try:
            resp = await self._fetch_with_retry(client, GDACS_RSS_URL)
            root = ET.fromstring(resp.text)
            alerts: list[dict[str, Any]] = []
            seen_ids: set[str] = set()
            for item in root.findall("./channel/item")[:30]:
                guid = item.findtext("guid") or item.findtext("link") or ""
                if not guid or guid in seen_ids:
                    continue
                seen_ids.add(guid)
                title = item.findtext("title") or "GDACS Alert"
                link = item.findtext("link") or GDACS_RSS_URL
                lat_el = item.find("{http://www.w3.org/2003/01/geo/wgs84_pos#}lat")
                lng_el = item.find("{http://www.w3.org/2003/01/geo/wgs84_pos#}long")
                lat = float(lat_el.text) if lat_el is not None and lat_el.text else None
                lng = float(lng_el.text) if lng_el is not None and lng_el.text else None
                alerts.append(
                    ExternalHazardEvent(
                        event_id=guid[:64],
                        source="gdacs_rss",
                        hazard_type="multi_hazard",
                        observed_at=now,
                        latitude=lat,
                        longitude=lng,
                        severity=title[:80],
                        source_url=link,
                        confidence=0.80,
                        provenance="EXTERNAL_HAZARD_ALERT",
                    ).model_dump(mode="json")
                )
            cache.data = alerts
            cache.last_successful_fetch = now
            cache.cache_created_at = now
            cache.cache_expires_at = now + timedelta(seconds=self.ttl_seconds)
            cache.last_error = None
            return {"success": True, "count": len(alerts), "alerts": alerts}
        except Exception as exc:
            cache.last_error = str(exc)
            return {"success": False, "error": str(exc)}

    async def sync_all(self, routing_engine: Any = None, force: bool = False) -> dict[str, Any]:
        async with self._sync_lock:
            now = datetime.now(timezone.utc)
            if not force and all(not c.is_stale(now) for c in self.caches.values()):
                return {"cached": True, "status": self.get_status(now)}

            async with httpx.AsyncClient() as client:
                w_res, eq_res, gd_res = await asyncio.gather(
                    self._sync_weather(client),
                    self._sync_earthquakes(client),
                    self._sync_gdacs(client),
                )

            if w_res.get("success") and routing_engine is not None:
                wd = w_res["data"]
                routing_engine.update_weather(
                    WeatherObservation(
                        timestamp=now,
                        lat=settings.geo_center_lat,
                        lng=settings.geo_center_lng,
                        rainfall_rate_mm_hr=float(wd["rainfall_rate_mm_hr"]),
                        rainfall_3h_mm=float(wd["forecast_rainfall_3h_mm"]),
                        rainfall_6h_mm=float(wd["forecast_rainfall_6h_mm"]),
                        source="open_meteo_live",
                        confidence=0.90,
                    )
                )

            all_ok = w_res.get("success") and eq_res.get("success") and gd_res.get("success")
            if self.active_mode != "SCENARIO_REPLAY":
                if all_ok:
                    self.active_mode = "LIVE_REAL_TIME"
                    self.fallback_reason = None
                else:
                    self.active_mode = "DEGRADED_LIVE"
                    self.fallback_reason = "One or more external telemetry feeds failed"

            return {
                "cached": False,
                "outcomes": {"weather": w_res, "earthquake": eq_res, "gdacs": gd_res},
                "status": self.get_status(now),
            }

    def get_status(self, now: datetime | None = None) -> dict[str, Any]:
        ref = now or datetime.now(timezone.utc)
        return {
            "active_mode": self.active_mode,
            "fallback_reason": self.fallback_reason,
            "sources": {name: cache.to_status(ref) for name, cache in self.caches.items()},
        }
