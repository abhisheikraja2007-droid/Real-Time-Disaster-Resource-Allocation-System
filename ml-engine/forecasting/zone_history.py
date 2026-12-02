from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import threading
from typing import Any, Optional

from config import settings
from schemas import DemandVector


@dataclass
class ZoneObservation:
    zone_id: str
    timestamp: datetime
    incident_id: str
    urgency_score: float
    confidence: float
    demand_vector: DemandVector
    latitude: float
    longitude: float
    source: str = "citizen"
    incident_type: str = "general"
    is_deduplicated: bool = False
    ingested_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class TimeBucket:
    bucket_start: datetime
    incident_ids: set[str] = field(default_factory=set)
    sos_arrivals: int = 0
    urgency_sum: float = 0.0
    urgency_max: float = 0.0
    confidence_sum: float = 0.0
    medical: int = 0
    food_water: int = 0
    rescue: int = 0
    shelter: int = 0


class ZoneHistoryStore:
    def __init__(
        self,
        bucket_minutes: int | None = None,
        retention_minutes: int | None = None,
    ) -> None:
        self.bucket_minutes = bucket_minutes or settings.forecast_bucket_minutes
        self.retention_minutes = retention_minutes or settings.forecast_lookback_minutes
        self._buckets: dict[str, dict[datetime, TimeBucket]] = defaultdict(dict)
        self._seen_incidents: dict[str, set[str]] = defaultdict(set)
        self._last_event_ts: dict[str, datetime] = {}
        self._last_major_ts: dict[str, datetime] = {}
        self._lock = threading.RLock()

    def _floor_bucket(self, ts: datetime) -> datetime:
        utc = ts.astimezone(timezone.utc)
        floored_min = (utc.minute // self.bucket_minutes) * self.bucket_minutes
        return utc.replace(minute=floored_min, second=0, microsecond=0)

    def add_observation(self, obs: ZoneObservation) -> bool:
        with self._lock:
            if obs.incident_id in self._seen_incidents[obs.zone_id]:
                return False
            self._seen_incidents[obs.zone_id].add(obs.incident_id)

            b_start = self._floor_bucket(obs.timestamp)
            bucket = self._buckets[obs.zone_id].get(b_start)
            if bucket is None:
                bucket = TimeBucket(bucket_start=b_start)
                self._buckets[obs.zone_id][b_start] = bucket

            bucket.incident_ids.add(obs.incident_id)
            bucket.sos_arrivals += 1
            bucket.urgency_sum += float(obs.urgency_score)
            bucket.urgency_max = max(bucket.urgency_max, float(obs.urgency_score))
            bucket.confidence_sum += float(obs.confidence)
            bucket.medical += int(obs.demand_vector.medical)
            bucket.food_water += int(obs.demand_vector.food_water)
            bucket.rescue += int(obs.demand_vector.rescue)
            bucket.shelter += int(obs.demand_vector.shelter)

            prev_ts = self._last_event_ts.get(obs.zone_id)
            if prev_ts is None or obs.timestamp > prev_ts:
                self._last_event_ts[obs.zone_id] = obs.timestamp
            if obs.urgency_score >= 70.0:
                prev_maj = self._last_major_ts.get(obs.zone_id)
                if prev_maj is None or obs.timestamp > prev_maj:
                    self._last_major_ts[obs.zone_id] = obs.timestamp

            self.cleanup(obs.timestamp)
            return True

    def cleanup(self, reference_time: datetime) -> int:
        cutoff = self._floor_bucket(reference_time) - timedelta(minutes=self.retention_minutes)
        removed = 0
        with self._lock:
            for zid in list(self._buckets.keys()):
                z_buckets = self._buckets[zid]
                old_keys = [k for k in z_buckets if k < cutoff]
                for k in old_keys:
                    removed += len(z_buckets[k].incident_ids)
                    del z_buckets[k]
                if not z_buckets:
                    del self._buckets[zid]
        return removed

    def query_window(self, zone_id: str, reference_time: datetime, window_minutes: int) -> dict[str, Any]:
        with self._lock:
            z_buckets = self._buckets.get(zone_id, {})
            if not z_buckets:
                return {
                    "has_history": False,
                    "buckets_present": 0,
                    "sos_count": 0,
                    "urgency_mean": 0.0,
                    "urgency_max": 0.0,
                    "medical": 0,
                    "food_water": 0,
                    "rescue": 0,
                    "shelter": 0,
                }

            ref_utc = reference_time.astimezone(timezone.utc)
            start_utc = ref_utc - timedelta(minutes=window_minutes)
            matched = [
                b for b_ts, b in z_buckets.items()
                if start_utc <= b_ts <= ref_utc
            ]
            if not matched:
                return {
                    "has_history": True,
                    "buckets_present": 0,
                    "sos_count": 0,
                    "urgency_mean": 0.0,
                    "urgency_max": 0.0,
                    "medical": 0,
                    "food_water": 0,
                    "rescue": 0,
                    "shelter": 0,
                }

            sos_total = sum(b.sos_arrivals for b in matched)
            urg_sum = sum(b.urgency_sum for b in matched)
            return {
                "has_history": True,
                "buckets_present": len(matched),
                "sos_count": sos_total,
                "urgency_mean": round(urg_sum / sos_total, 2) if sos_total > 0 else 0.0,
                "urgency_max": round(max(b.urgency_max for b in matched), 2),
                "medical": sum(b.medical for b in matched),
                "food_water": sum(b.food_water for b in matched),
                "rescue": sum(b.rescue for b in matched),
                "shelter": sum(b.shelter for b in matched),
            }

    def get_zone_timestamps(self, zone_id: str) -> tuple[Optional[datetime], Optional[datetime]]:
        with self._lock:
            return self._last_event_ts.get(zone_id), self._last_major_ts.get(zone_id)

    def tracked_zone_ids(self) -> list[str]:
        with self._lock:
            return sorted(self._buckets.keys())

    def total_observations(self) -> int:
        with self._lock:
            return sum(len(s) for s in self._seen_incidents.values())
