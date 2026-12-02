from datetime import datetime, timezone
import json
from pathlib import Path
import threading
from typing import Any, Optional

from config import settings
from schemas import AssignmentLock, OverrideAuditRecord


class OverrideStore:
    def __init__(
        self,
        audit_path: Optional[Path] = None,
        locks_path: Optional[Path] = None,
    ) -> None:
        self.audit_path = audit_path or (settings.base_dir / "data" / "coordinator_overrides.jsonl")
        self.locks_path = locks_path or (settings.base_dir / "data" / "coordinator_locks.json")
        self._lock = threading.RLock()
        self._records: list[OverrideAuditRecord] = []
        self._by_idempotency: dict[str, OverrideAuditRecord] = {}
        self._locks: dict[str, AssignmentLock] = {}
        self.corrupted_lines: int = 0
        self.total_relevant_decisions: int = 0
        self._load_existing()

    def _load_existing(self) -> None:
        with self._lock:
            self._records.clear()
            self._by_idempotency.clear()
            self.corrupted_lines = 0
            if self.audit_path.exists():
                for line in self.audit_path.read_text(encoding="utf-8").splitlines():
                    raw = line.strip()
                    if not raw:
                        continue
                    try:
                        rec = OverrideAuditRecord.model_validate_json(raw)
                        self._records.append(rec)
                        self._by_idempotency[rec.idempotency_key] = rec
                    except Exception:
                        self.corrupted_lines += 1

            self._locks.clear()
            if self.locks_path.exists():
                try:
                    data = json.loads(self.locks_path.read_text(encoding="utf-8"))
                    for item in data:
                        lk = AssignmentLock(**item)
                        self._locks[lk.lock_id] = lk
                except Exception:
                    pass

    def record_relevant_decisions(self, count: int) -> None:
        with self._lock:
            self.total_relevant_decisions += max(0, int(count))

    def get_by_idempotency(self, key: str) -> Optional[OverrideAuditRecord]:
        with self._lock:
            return self._by_idempotency.get(key)

    def append_record(self, record: OverrideAuditRecord) -> OverrideAuditRecord:
        with self._lock:
            self.audit_path.parent.mkdir(parents=True, exist_ok=True)
            payload = record.model_dump_json() + "\n"
            with self.audit_path.open("a", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
            self._records.append(record)
            self._by_idempotency[record.idempotency_key] = record
            return record

    def list_records(self, limit: Optional[int] = None) -> list[OverrideAuditRecord]:
        with self._lock:
            items = list(self._records)
            if limit is not None and limit > 0:
                return items[-limit:]
            return items

    def _persist_locks(self) -> None:
        self.locks_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.locks_path.with_suffix(".tmp")
        serialized = [lk.model_dump(mode="json") for lk in self._locks.values()]
        tmp.write_text(json.dumps(serialized, indent=2), encoding="utf-8")
        tmp.replace(self.locks_path)

    def create_lock(self, lock: AssignmentLock) -> AssignmentLock:
        with self._lock:
            self._locks[lock.lock_id] = lock
            self._persist_locks()
            return lock

    def get_active_locks(self) -> list[AssignmentLock]:
        with self._lock:
            now = datetime.now(timezone.utc)
            active: list[AssignmentLock] = []
            changed = False
            for lk in self._locks.values():
                if lk.lock_status == "active" and lk.expires_at is not None and lk.expires_at <= now:
                    lk.lock_status = "expired"
                    changed = True
                if lk.lock_status == "active":
                    active.append(lk)
            if changed:
                self._persist_locks()
            return active

    def find_conflict(
        self,
        vehicle_id: Optional[str] = None,
        entity_id: Optional[str] = None,
    ) -> Optional[AssignmentLock]:
        for lk in self.get_active_locks():
            if vehicle_id and lk.vehicle_id == vehicle_id:
                return lk
            if entity_id and lk.entity_id == entity_id:
                return lk
        return None

    def release_lock(self, lock_id: str, reason: str = "released_by_coordinator") -> Optional[AssignmentLock]:
        with self._lock:
            lk = self._locks.get(lock_id)
            if lk is None:
                return None
            lk.lock_status = "released"
            lk.lock_reason = f"{lk.lock_reason} | {reason}"
            self._persist_locks()
            return lk

    def supersede_lock(self, lock_id: str, new_override_id: str) -> Optional[AssignmentLock]:
        with self._lock:
            lk = self._locks.get(lock_id)
            if lk is None:
                return None
            lk.lock_status = "superseded"
            lk.lock_reason = f"{lk.lock_reason} | superseded_by:{new_override_id}"
            self._persist_locks()
            return lk

    def get_summary(self) -> dict[str, Any]:
        with self._lock:
            records = list(self._records)
            total = len(records)
            applied = [r for r in records if r.execution_status == "applied"]
            failed = [r for r in records if r.execution_status in ("failed", "rejected")]
            by_action: dict[str, int] = {}
            by_reason: dict[str, int] = {}
            for r in applied:
                by_action[r.action_type] = by_action.get(r.action_type, 0) + 1
                by_reason[r.reason_category] = by_reason.get(r.reason_category, 0) + 1
            denom = max(len(applied), self.total_relevant_decisions)
            override_rate = round(len(applied) / denom, 4) if denom > 0 else None
            return {
                "total_overrides": total,
                "applied_overrides": len(applied),
                "failed_or_rejected_overrides": len(failed),
                "total_relevant_decisions": self.total_relevant_decisions,
                "override_rate": override_rate,
                "by_action_type": by_action,
                "by_reason_category": by_reason,
                "active_locks": [lk.model_dump(mode="json") for lk in self.get_active_locks()],
                "recent_overrides": [r.model_dump(mode="json") for r in records[-10:]],
                "corrupted_lines_skipped": self.corrupted_lines,
            }
