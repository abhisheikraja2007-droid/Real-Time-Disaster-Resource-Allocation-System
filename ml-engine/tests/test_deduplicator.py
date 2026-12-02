from datetime import datetime, timedelta, timezone

from models.nlp_models import get_nlp_manager
from schemas import SOSIncident
from services.deduplicator import SpatioTemporalDeduplicator


def test_exact_and_semantic_deduplication_and_window_bounds() -> None:
    mgr = get_nlp_manager()
    mgr.load_models()
    dedup = SpatioTemporalDeduplicator(
        embedder=mgr.embedder,
        classifier=mgr.classifier,
        similarity_threshold=0.80,
        window_seconds=900,
    )

    t0 = datetime(2026, 12, 2, 4, 0, tzinfo=timezone.utc)
    incidents = [
        SOSIncident(
            id="i1",
            lat=13.0827,
            lng=80.2707,
            raw_text="15 people trapped near the old bridge. Need rescue.",
            timestamp=t0,
            source="citizen",
        ),
        SOSIncident(
            id="i2",
            lat=13.0827,
            lng=80.2707,
            raw_text="15 people trapped near the old bridge. Need rescue.",
            timestamp=t0 + timedelta(minutes=2),
            source="responder",
        ),
        SOSIncident(
            id="i3",
            lat=13.0830,
            lng=80.2710,
            raw_text="Help! Around 15 people trapped near old bridge, need rescue!",
            timestamp=t0 + timedelta(minutes=5),
            source="citizen",
        ),
        SOSIncident(
            id="i4",
            lat=13.0827,
            lng=80.2707,
            raw_text="15 people trapped near the old bridge. Need rescue.",
            timestamp=t0 + timedelta(minutes=25),
            source="citizen",
        ),
        SOSIncident(
            id="i5",
            lat=12.9900,
            lng=80.1750,
            raw_text="need food and water for 20 stranded residents",
            timestamp=t0 + timedelta(minutes=3),
            source="citizen",
        ),
    ]

    res = dedup.deduplicate(incidents)
    assert res.exact_duplicate_count == 1
    assert res.near_duplicate_count == 1
    assert len(res.clusters) == 3

    first_cluster = res.clusters[0]
    assert first_cluster.corroboration_count == 3
    assert first_cluster.source_counts["citizen"] == 2
    assert first_cluster.source_counts["responder"] == 1
    assert len(res.merge_audit) == 2
