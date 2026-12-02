from collections import defaultdict
from datetime import datetime
import json
import logging
import time
from typing import Any

from explainability.decision_explainer import DecisionExplainer
from models.nlp_models import NLPModelManager, get_nlp_manager
from models.urgency_scorer import UrgencyScorer, compute_waiting_penalty
from schemas import DemandVector, SOSIncident, TriageResponse, VulnerabilityFlag, ZoneState
from services.deduplicator import IncidentCluster, SpatioTemporalDeduplicator
from services.extractor import ResourceExtractor
from spatial_grid import h3_to_center

logger = logging.getLogger("ml_engine.triage")


def run_triage(
    incidents: list[SOSIncident],
    reference_time: datetime,
    nlp_manager: NLPModelManager | None = None,
    urgency_scorer: UrgencyScorer | None = None,
    similarity_threshold: float = 0.80,
) -> TriageResponse:
    start = time.perf_counter()
    if not incidents:
        return TriageResponse(
            success=True,
            zones=[],
            processed_count=0,
            duplicate_count=0,
            cluster_count=0,
            filtered_count=0,
            processing_time_ms=0.0,
            model_version="phase_1_v1",
        )

    manager = nlp_manager or get_nlp_manager()
    if not manager.classifier.loaded:
        manager.classifier.load()

    dedup = SpatioTemporalDeduplicator(
        embedder=manager.embedder if manager.embedder.loaded else None,
        classifier=manager.classifier,
        similarity_threshold=similarity_threshold,
    )
    dedup_res = dedup.deduplicate(incidents)

    extractor = ResourceExtractor(classifier=manager.classifier)
    clusters_by_zone: dict[str, list[tuple[IncidentCluster, Any]]] = defaultdict(list)
    filtered_count = 0

    t_ext0 = time.perf_counter()
    for cluster in dedup_res.clusters:
        ext = extractor.extract(
            cluster.primary_text,
            corroboration_count=cluster.corroboration_count,
        )
        if not ext.is_actionable:
            filtered_count += 1
            continue
        clusters_by_zone[cluster.h3_zone_id].append((cluster, ext))
    extraction_ms = round((time.perf_counter() - t_ext0) * 1000.0, 3)

    t_urg0 = time.perf_counter()
    zones: list[ZoneState] = []

    for zone_id, items in clusters_by_zone.items():
        center_lat, center_lng = h3_to_center(zone_id)
        med = fw = res = sh = 0
        total_corr = 0
        total_inc = 0
        uniq_sources: set[str] = set()
        responder_verified = 0
        trapped_count = 0
        med_trauma_count = 0
        child_eld_count = 0
        rising_water = 0
        infra_collapse = 0
        max_wait_mins = 0.0
        max_sev = 0.0

        merged_flags: dict[str, VulnerabilityFlag] = {}

        for cluster, ext in items:
            med += ext.demand_vector.medical
            fw += ext.demand_vector.food_water
            res += ext.demand_vector.rescue
            sh += ext.demand_vector.shelter
            total_corr += cluster.corroboration_count
            total_inc += len(cluster.all_reports)
            uniq_sources.update(cluster.unique_sources)
            if "responder" in cluster.source_counts:
                responder_verified = 1

            wait_mins = max(0.0, (reference_time - cluster.first_reported_at).total_seconds() / 60.0)
            if wait_mins > max_wait_mins:
                max_wait_mins = wait_mins
            if ext.severity_score > max_sev:
                max_sev = ext.severity_score

            vf = ext.vulnerability_flags
            if vf["trapped_victims"].detected:
                trapped_count += 1
            if vf["medical_trauma"].detected:
                med_trauma_count += 1
            if vf["children_elderly"].detected:
                child_eld_count += 1
            if vf["rising_water"].detected:
                rising_water = 1
            if vf["infrastructure_collapse"].detected:
                infra_collapse = 1

            for fname, flag in vf.items():
                prev = merged_flags.get(fname)
                if prev is None or (flag.detected and flag.confidence > prev.confidence):
                    merged_flags[fname] = flag

        zone_features = {
            "total_corroboration_count": float(total_corr),
            "responder_verified_flag": float(responder_verified),
            "trapped_victims_count": float(trapped_count),
            "medical_trauma_count": float(med_trauma_count),
            "children_elderly_count": float(child_eld_count),
            "rising_water_flag": float(rising_water),
            "infrastructure_collapse_flag": float(infra_collapse),
            "medical_demand": float(med),
            "rescue_demand": float(res),
            "food_water_demand": float(fw),
            "shelter_demand": float(sh),
            "unfulfilled_time_mins": float(round(max_wait_mins, 2)),
            "waiting_time_penalty": compute_waiting_penalty(max_wait_mins),
            "incident_count": float(total_inc),
            "unique_source_count": float(len(uniq_sources)),
            "severity_score": float(max_sev),
        }

        if urgency_scorer is not None and urgency_scorer.loaded:
            pred = urgency_scorer.predict_urgency(zone_features)
            urgency_score = float(pred["urgency_score"])
            urgency_drivers = list(pred["urgency_drivers"])
        else:
            urgency_score = round(min(100.0, max_sev + 0.08 * compute_waiting_penalty(max_wait_mins)), 2)
            urgency_drivers = ["fallback_heuristic"]

        zone_obj = ZoneState(
            zone_id=zone_id,
            center_lat=round(center_lat, 6),
            center_lng=round(center_lng, 6),
            urgency_score=urgency_score,
            demand_vector=DemandVector(medical=med, food_water=fw, rescue=res, shelter=sh),
            unfulfilled_time_mins=round(max_wait_mins, 2),
            incident_count=total_inc,
            corroboration_count=total_corr,
            vulnerability_flags=merged_flags,
            urgency_drivers=urgency_drivers,
        )
        zone_obj.explanation = DecisionExplainer().explain_zone_triage(
            zone_obj,
            features=zone_features,
            scorer=urgency_scorer,
            model_version="phase_1_v1",
        )
        zones.append(zone_obj)

    zones.sort(key=lambda z: z.urgency_score, reverse=True)
    urgency_ms = round((time.perf_counter() - t_urg0) * 1000.0, 3)
    total_ms = round((time.perf_counter() - start) * 1000.0, 3)

    logger.info(
        json.dumps(
            {
                "event": "triage_completed",
                "processed_count": len(incidents),
                "cluster_count": len(dedup_res.clusters),
                "duplicate_count": dedup_res.total_duplicate_count,
                "filtered_count": filtered_count,
                "zone_count": len(zones),
                "extraction_ms": extraction_ms,
                "urgency_ms": urgency_ms,
                "processing_time_ms": total_ms,
                **dedup_res.timings_ms,
            }
        )
    )

    return TriageResponse(
        success=True,
        zones=zones,
        processed_count=len(incidents),
        duplicate_count=dedup_res.total_duplicate_count,
        cluster_count=len(dedup_res.clusters),
        filtered_count=filtered_count,
        processing_time_ms=total_ms,
        model_version="phase_1_v1",
    )
