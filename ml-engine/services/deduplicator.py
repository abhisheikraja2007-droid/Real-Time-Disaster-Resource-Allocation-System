from dataclasses import dataclass, field
from datetime import datetime
import time
from typing import Any
import h3
import numpy as np

from config import settings
from models.nlp_models import EmergencyClassifier, SemanticEmbedder
from schemas import SOSIncident
from spatial_grid import latlng_to_h3


def normalize_text(text: str) -> str:
    return " ".join(text.lower().strip().split())


@dataclass
class MergeAuditEntry:
    incident_id: str
    merged_into_cluster: str
    merge_type: str
    similarity: float
    reason: str


@dataclass
class IncidentCluster:
    cluster_id: str
    canonical_incident_id: str
    primary_text: str
    all_reports: list[SOSIncident]
    first_reported_at: datetime
    last_reported_at: datetime
    corroboration_count: int
    unique_sources: set[str]
    source_counts: dict[str, int]
    embedding_key: str
    h3_zone_id: str
    category: str
    semantic_confidence: float
    incident_status: str
    duplicate_report_ids: list[str] = field(default_factory=list)
    similarity_scores: dict[str, float] = field(default_factory=dict)
    _embedding: np.ndarray | None = field(default=None, repr=False)


@dataclass
class DeduplicationResult:
    clusters: list[IncidentCluster]
    exact_duplicate_count: int
    near_duplicate_count: int
    total_duplicate_count: int
    merge_audit: list[MergeAuditEntry]
    timings_ms: dict[str, float]


def _dominant_category(scores: dict[str, float]) -> str:
    if not scores:
        return "general"
    best_label, best_val = max(scores.items(), key=lambda kv: kv[1])
    return best_label if best_val >= 0.3 else "general"


def _categories_compatible(cat_a: str, cat_b: str) -> bool:
    if cat_a == cat_b:
        return True
    if cat_a == "general" or cat_b == "general":
        return True
    return False


class SpatioTemporalDeduplicator:
    def __init__(
        self,
        embedder: SemanticEmbedder | None = None,
        classifier: EmergencyClassifier | None = None,
        similarity_threshold: float = 0.80,
        window_seconds: int = 900,
    ) -> None:
        self.embedder = embedder
        self.classifier = classifier
        self.similarity_threshold = similarity_threshold
        self.window_seconds = window_seconds

    def deduplicate(
        self,
        incidents: list[SOSIncident],
        resolution: int | None = None,
    ) -> DeduplicationResult:
        if not incidents:
            return DeduplicationResult(
                clusters=[],
                exact_duplicate_count=0,
                near_duplicate_count=0,
                total_duplicate_count=0,
                merge_audit=[],
                timings_ms={
                    "spatial_filtering_ms": 0.0,
                    "embedding_ms": 0.0,
                    "similarity_ms": 0.0,
                    "clustering_ms": 0.0,
                },
            )

        res = resolution if resolution is not None else settings.h3_resolution
        ordered = sorted(incidents, key=lambda x: x.timestamp)
        texts = [inc.raw_text for inc in ordered]

        t_emb0 = time.perf_counter()
        if self.embedder is not None and self.embedder.loaded:
            embeddings = self.embedder.encode(texts)
        else:
            embeddings = np.zeros((len(ordered), 384), dtype=np.float32)

        if self.classifier is not None and self.classifier.loaded:
            cat_scores = self.classifier.predict(texts)
        else:
            cat_scores = [{} for _ in texts]
        embedding_ms = round((time.perf_counter() - t_emb0) * 1000.0, 3)

        clusters: list[IncidentCluster] = []
        clusters_by_cell: dict[str, list[IncidentCluster]] = {}
        cluster_by_inc_id: dict[str, IncidentCluster] = {}
        merge_audit: list[MergeAuditEntry] = []
        exact_dups = 0
        near_dups = 0

        spatial_ms = 0.0
        similarity_ms = 0.0
        clustering_ms = 0.0

        for idx, inc in enumerate(ordered):
            t_sp0 = time.perf_counter()
            cell = latlng_to_h3(inc.lat, inc.lng, resolution=res)
            neighbor_cells = h3.grid_disk(cell, 1)
            candidates: list[IncidentCluster] = []
            for ncell in neighbor_cells:
                for cl in clusters_by_cell.get(ncell, []):
                    dt_last = abs((inc.timestamp - cl.last_reported_at).total_seconds())
                    dt_first = abs((inc.timestamp - cl.first_reported_at).total_seconds())
                    if dt_last <= self.window_seconds or dt_first <= self.window_seconds:
                        candidates.append(cl)
            spatial_ms += (time.perf_counter() - t_sp0) * 1000.0

            norm = normalize_text(inc.raw_text)
            inc_cat = _dominant_category(cat_scores[idx])
            inc_vec = embeddings[idx]

            matched_cluster: IncidentCluster | None = None
            merge_type = ""
            best_sim = 0.0
            reason = ""

            if inc.duplicate_of and inc.duplicate_of in cluster_by_inc_id:
                matched_cluster = cluster_by_inc_id[inc.duplicate_of]
                merge_type = "exact"
                best_sim = 1.0
                reason = f"Explicit duplicate_of={inc.duplicate_of}"
            else:
                t_sim0 = time.perf_counter()
                for cand in candidates:
                    if normalize_text(cand.primary_text) == norm:
                        matched_cluster = cand
                        merge_type = "exact"
                        best_sim = 1.0
                        reason = "Exact normalized text match within 15-min H3 disk"
                        break
                    if not _categories_compatible(inc_cat, cand.category):
                        continue
                    if cand._embedding is not None and np.any(inc_vec) and np.any(cand._embedding):
                        sim = float(np.dot(inc_vec, cand._embedding))
                        if sim >= self.similarity_threshold and sim > best_sim:
                            matched_cluster = cand
                            merge_type = "near"
                            best_sim = sim
                            reason = f"Semantic similarity {sim:.3f} >= {self.similarity_threshold}"
                if matched_cluster is None and inc.related_incident_id and inc.related_incident_id in cluster_by_inc_id:
                    cand = cluster_by_inc_id[inc.related_incident_id]
                    if abs((inc.timestamp - cand.last_reported_at).total_seconds()) <= self.window_seconds:
                        matched_cluster = cand
                        merge_type = "near"
                        best_sim = float(np.dot(inc_vec, cand._embedding)) if cand._embedding is not None else 0.80
                        reason = f"Explicit related_incident_id={inc.related_incident_id} within 15-min window"
                similarity_ms += (time.perf_counter() - t_sim0) * 1000.0

            t_cl0 = time.perf_counter()
            if matched_cluster is not None:
                matched_cluster.all_reports.append(inc)
                matched_cluster.duplicate_report_ids.append(inc.id)
                matched_cluster.similarity_scores[inc.id] = round(best_sim, 4)
                if inc.timestamp < matched_cluster.first_reported_at:
                    matched_cluster.first_reported_at = inc.timestamp
                if inc.timestamp > matched_cluster.last_reported_at:
                    matched_cluster.last_reported_at = inc.timestamp

                source_key = f"{inc.source}:{inc.id}" if inc.source == "citizen" else inc.source
                if source_key not in matched_cluster.unique_sources:
                    matched_cluster.unique_sources.add(source_key)
                    matched_cluster.source_counts[inc.source] = (
                        matched_cluster.source_counts.get(inc.source, 0) + 1
                    )
                    matched_cluster.corroboration_count += 1

                cluster_by_inc_id[inc.id] = matched_cluster
                if merge_type == "exact":
                    exact_dups += 1
                else:
                    near_dups += 1
                merge_audit.append(
                    MergeAuditEntry(
                        incident_id=inc.id,
                        merged_into_cluster=matched_cluster.cluster_id,
                        merge_type=merge_type,
                        similarity=round(best_sim, 4),
                        reason=reason,
                    )
                )
            else:
                cid = f"clu_{len(clusters) + 1:04d}"
                source_key = f"{inc.source}:{inc.id}" if inc.source == "citizen" else inc.source
                new_cluster = IncidentCluster(
                    cluster_id=cid,
                    canonical_incident_id=inc.id,
                    primary_text=inc.raw_text,
                    all_reports=[inc],
                    first_reported_at=inc.timestamp,
                    last_reported_at=inc.timestamp,
                    corroboration_count=1,
                    unique_sources={source_key},
                    source_counts={inc.source: 1},
                    embedding_key=f"emb_{inc.id}",
                    h3_zone_id=cell,
                    category=inc_cat,
                    semantic_confidence=round(max(cat_scores[idx].values(), default=0.5), 4),
                    incident_status=inc.status,
                    _embedding=inc_vec,
                )
                clusters.append(new_cluster)
                clusters_by_cell.setdefault(cell, []).append(new_cluster)
                cluster_by_inc_id[inc.id] = new_cluster
            clustering_ms += (time.perf_counter() - t_cl0) * 1000.0

        return DeduplicationResult(
            clusters=clusters,
            exact_duplicate_count=exact_dups,
            near_duplicate_count=near_dups,
            total_duplicate_count=exact_dups + near_dups,
            merge_audit=merge_audit,
            timings_ms={
                "spatial_filtering_ms": round(spatial_ms, 3),
                "embedding_ms": embedding_ms,
                "similarity_ms": round(similarity_ms, 3),
                "clustering_ms": round(clustering_ms, 3),
            },
        )
