import numpy as np
from fastapi.testclient import TestClient

from main import app
from models.nlp_models import get_nlp_manager


def test_nlp_singleton_and_model_status() -> None:
    with TestClient(app) as client:
        resp = client.get("/api/ml/model-status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["embedding_model_name"] == "sentence-transformers/all-MiniLM-L6-v2"
    assert data["embedding_dimension"] == 384
    assert data["selected_device"] in ("cpu", "cuda")
    assert data["embedding_model_loaded"] is True
    assert data["classifier_loaded"] is True
    assert data["urgency_model_loaded"] is True


def test_embedding_shape_normalization_and_cache() -> None:
    mgr = get_nlp_manager()
    mgr.load_models()
    vecs = mgr.embedder.encode(["Need ambulance urgently", "People trapped in flood"])
    assert vecs.shape == (2, 384)
    norms = np.linalg.norm(vecs, axis=1)
    assert np.allclose(norms, 1.0, atol=1e-4)

    hits_before = mgr.embedder.cache_hits
    _ = mgr.embedder.encode(["need ambulance urgently"])
    assert mgr.embedder.cache_hits > hits_before
