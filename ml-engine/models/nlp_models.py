import logging
import os
import re
import threading
import time
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.multiclass import OneVsRestClassifier

logger = logging.getLogger("ml_engine.nlp")

LABELS = ["medical", "food_water", "rescue", "shelter"]

_SEED_CORPUS: list[tuple[str, list[int]]] = [
    ("need ambulance urgently injured person bleeding", [1, 0, 0, 0]),
    ("elderly patient heart trouble need doctor asap", [1, 0, 0, 0]),
    ("multiple casualties near junction need medical kit", [1, 0, 0, 0]),
    ("diabetic patient needs insulin and first aid", [1, 0, 0, 0]),
    ("pregnant woman in labor need medical help", [1, 0, 0, 0]),
    ("need food and water for 25 people", [0, 1, 0, 0]),
    ("no drinking water since morning plz send rations", [0, 1, 0, 0]),
    ("infants need milk and clean water urgently", [0, 1, 0, 0]),
    ("stranded family starving need food packets", [0, 1, 0, 0]),
    ("people trapped in water send boat", [0, 0, 1, 0]),
    ("3 ppl stuck near bridge help rescue", [0, 0, 1, 0]),
    ("building collapsed people under rubble", [0, 0, 1, 0]),
    ("water rising fast trapped on roof help", [0, 0, 1, 0]),
    ("house flooded need shelter evacuation", [0, 0, 0, 1]),
    ("20 displaced residents need emergency shelter beds", [0, 0, 0, 1]),
    ("roof blown off seeking safe shelter camp", [0, 0, 0, 1]),
    ("evacuate our street water entered ground floor", [0, 0, 1, 1]),
    ("building collapsed near bridge need rescue and ambulance", [1, 0, 1, 0]),
    ("flash flood surge trapped on terrace send boat and medical", [1, 0, 1, 0]),
    ("30 people stranded without food water or shelter", [0, 1, 0, 1]),
]

_RULE_PATTERNS: dict[str, re.Pattern[str]] = {
    "medical": re.compile(r"\b(medic|ambulance|injur|blood|doctor|hospital|bleed|heart|insulin|casualt|hurt)\w*", re.I),
    "food_water": re.compile(r"\b(food|water|hungry|thirst|ration|drink|milk|starv)\w*", re.I),
    "rescue": re.compile(r"\b(trap|trapped|stuck|flood|rubble|collapse|collasp|rescue|boat|drown|missing|fire)\w*", re.I),
    "shelter": re.compile(r"\b(shelter|homeless|evacuat|camp|bed|displac)\w*", re.I),
}


def detect_best_device() -> str:
    try:
        import torch

        if torch.cuda.is_available():
            try:
                _ = torch.zeros(1, device="cuda")
                return "cuda"
            except Exception as exc:
                logger.warning("CUDA detected but tensor allocation failed (%s); falling back to cpu", exc)
    except Exception as exc:
        logger.warning("PyTorch CUDA check failed (%s); using cpu", exc)
    return "cpu"


class SemanticEmbedder:
    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        self.model_name = model_name
        self.embedding_dim = 384
        self.device = "cpu"
        self.loaded = False
        self.load_error: str | None = None
        self._model: Any = None
        self._cache: dict[str, np.ndarray] = {}
        self._lock = threading.Lock()
        self.cache_hits = 0
        self.cache_misses = 0

    def load(self) -> None:
        if self.loaded:
            return
        if os.getenv("LOW_MEMORY_MODE", "").lower() in {"1", "true", "yes"}:
            self._model = HashingVectorizer(
                n_features=self.embedding_dim,
                ngram_range=(1, 2),
                norm="l2",
                alternate_sign=False,
                dtype=np.float32,
            )
            self.device = "cpu"
            self.loaded = True
            self.load_error = None
            return
        from sentence_transformers import SentenceTransformer

        device = detect_best_device()
        try:
            self._model = SentenceTransformer(self.model_name, device=device)
            test_vec = self._model.encode(["warmup"], normalize_embeddings=True, show_progress_bar=False)
            if test_vec.shape[-1] != self.embedding_dim:
                self.embedding_dim = int(test_vec.shape[-1])
            self.device = device
            self.loaded = True
            self.load_error = None
        except Exception as exc:
            if device == "cuda":
                logger.warning("CUDA model load failed (%s); retrying on cpu", exc)
                self._model = SentenceTransformer(self.model_name, device="cpu")
                test_vec = self._model.encode(["warmup"], normalize_embeddings=True, show_progress_bar=False)
                self.embedding_dim = int(test_vec.shape[-1])
                self.device = "cpu"
                self.loaded = True
                self.load_error = None
            else:
                self.load_error = str(exc)
                self.loaded = False
                raise

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.embedding_dim), dtype=np.float32)
        if not self.loaded or self._model is None:
            raise RuntimeError("SemanticEmbedder is not loaded")

        results: list[np.ndarray | None] = [None] * len(texts)
        missing_indices: list[int] = []
        missing_texts: list[str] = []

        with self._lock:
            for idx, text in enumerate(texts):
                key = " ".join(text.lower().strip().split())
                cached = self._cache.get(key)
                if cached is not None:
                    results[idx] = cached
                    self.cache_hits += 1
                else:
                    missing_indices.append(idx)
                    missing_texts.append(text)
                    self.cache_misses += 1

        if missing_texts:
            if isinstance(self._model, HashingVectorizer):
                encoded = self._model.transform(missing_texts).toarray().astype(np.float32)
            else:
                encoded = self._model.encode(
                    missing_texts,
                    normalize_embeddings=True,
                    batch_size=32,
                    show_progress_bar=False,
                    convert_to_numpy=True,
                ).astype(np.float32)
            with self._lock:
                for pos, idx in enumerate(missing_indices):
                    vec = encoded[pos]
                    key = " ".join(texts[idx].lower().strip().split())
                    if len(self._cache) < 10_000:
                        self._cache[key] = vec
                    results[idx] = vec

        return np.vstack([r for r in results if r is not None])

    def cache_hit_rate(self) -> float:
        total = self.cache_hits + self.cache_misses
        return round(self.cache_hits / total, 4) if total > 0 else 0.0


class EmergencyClassifier:
    def __init__(self) -> None:
        self.classifier_type = "hybrid_tfidf_logreg_rules"
        self.loaded = False
        self._vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=1000)
        self._clf = OneVsRestClassifier(LogisticRegression(C=2.0, max_iter=300, random_state=42))

    def load(self) -> None:
        if self.loaded:
            return
        texts = [t for t, _ in _SEED_CORPUS]
        y = np.array([lbl for _, lbl in _SEED_CORPUS], dtype=np.int32)
        x = self._vectorizer.fit_transform(texts)
        self._clf.fit(x, y)
        self.loaded = True

    def predict(self, texts: list[str]) -> list[dict[str, float]]:
        if not texts:
            return []
        if not self.loaded:
            raise RuntimeError("EmergencyClassifier is not loaded")

        x = self._vectorizer.transform(texts)
        probs = self._clf.predict_proba(x)
        outputs: list[dict[str, float]] = []

        for idx, text in enumerate(texts):
            scores: dict[str, float] = {}
            for col, label in enumerate(LABELS):
                ml_prob = float(probs[idx, col])
                rule_hit = 1.0 if _RULE_PATTERNS[label].search(text) else 0.0
                combined = min(0.99, 0.55 * ml_prob + 0.45 * rule_hit) if rule_hit > 0 else ml_prob * 0.75
                scores[label] = round(combined, 4)
            outputs.append(scores)
        return outputs


class NLPModelManager:
    def __init__(self) -> None:
        self.embedder = SemanticEmbedder()
        self.classifier: Any = EmergencyClassifier()
        self.fallback_active = False
        self.init_duration_ms: float = 0.0
        self._lock = threading.Lock()
        self._initialized = False

    def load_models(self) -> None:
        with self._lock:
            if self._initialized:
                return
            start = time.perf_counter()
            from pathlib import Path
            low_mem = os.getenv("LOW_MEMORY_MODE", "").lower() in {"1", "true", "yes"}
            deberta_dir = Path(__file__).resolve().parent.parent / "data" / "triage_deberta"
            if not low_mem and deberta_dir.exists() and (deberta_dir / "config.json").exists():
                try:
                    from models.deberta_classifier import DebertaDisasterClassifier
                    deberta = DebertaDisasterClassifier(deberta_dir)
                    deberta.load()
                    self.classifier = deberta
                    self.fallback_active = False
                except Exception as exc:
                    logger.warning("Failed to load DeBERTa checkpoint (%s); using fallback classifier", exc)
                    self.classifier = EmergencyClassifier()
                    self.classifier.load()
                    self.fallback_active = True
            else:
                self.classifier = EmergencyClassifier()
                self.classifier.load()
                self.fallback_active = True

            try:
                self.embedder.load()
            except Exception as exc:
                logger.error("Failed to load SemanticEmbedder: %s", exc)
            self.init_duration_ms = round((time.perf_counter() - start) * 1000.0, 2)
            self._initialized = True
            logger.info(
                "NLP models initialized | device=%s embed_loaded=%s clf=%s fallback=%s duration_ms=%.2f",
                self.embedder.device,
                self.embedder.loaded,
                self.classifier.classifier_type,
                self.fallback_active,
                self.init_duration_ms,
            )

    def get_status(self) -> dict[str, Any]:
        return {
            "embedding_model_name": self.embedder.model_name,
            "embedding_dimension": self.embedder.embedding_dim,
            "selected_device": self.embedder.device,
            "embedding_model_loaded": self.embedder.loaded,
            "embedding_cache_hit_rate": self.embedder.cache_hit_rate(),
            "classifier_type": self.classifier.classifier_type,
            "classifier_loaded": self.classifier.loaded,
            "classifier_fallback_active": self.fallback_active,
            "model_init_duration_ms": self.init_duration_ms,
        }


_manager: NLPModelManager | None = None
_manager_lock = threading.Lock()


def get_nlp_manager() -> NLPModelManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = NLPModelManager()
        return _manager
