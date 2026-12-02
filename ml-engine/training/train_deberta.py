from datetime import datetime, timezone
import json
from pathlib import Path
import random
import time
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score
import torch
from torch.utils.data import DataLoader, Dataset
from transformers import (
    AutoModelForSequenceClassification,
    AutoTokenizer,
    DataCollatorWithPadding,
    get_linear_schedule_with_warmup,
)

from models.calibration import TemperatureScaler

BASE_DIR = Path(__file__).resolve().parent.parent
PROC_DIR = BASE_DIR / "data" / "processed"
CANDIDATE_DIR = BASE_DIR / "data" / "triage_deberta_candidate"
EXP_DIR = BASE_DIR / "experiments"


class TextDataset(Dataset):
    def __init__(self, texts: list[str], labels: list[int], tokenizer: Any, max_length: int) -> None:
        self.encodings = tokenizer(texts, truncation=True, max_length=max_length)
        self.labels = labels

    def __len__(self) -> int:
        return len(self.labels)

    def __getitem__(self, idx: int) -> dict[str, Any]:
        item = {k: v[idx] for k, v in self.encodings.items()}
        item["labels"] = self.labels[idx]
        return item


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def compute_class_weights(labels: list[int], num_classes: int) -> torch.Tensor:
    counts = np.bincount(labels, minlength=num_classes).astype(np.float64)
    counts = np.maximum(counts, 1.0)
    weights = np.sqrt(np.sum(counts) / (num_classes * counts))
    weights = np.clip(weights, 0.5, 3.0)
    return torch.tensor(weights, dtype=torch.float32)


def evaluate_loop(model: Any, loader: DataLoader, device: str, loss_fn: Any) -> tuple[float, float, np.ndarray, np.ndarray]:
    model.eval()
    total_loss = 0.0
    all_logits: list[np.ndarray] = []
    all_labels: list[np.ndarray] = []

    with torch.no_grad():
        for batch in loader:
            labels = batch.pop("labels").to(device)
            inputs = {k: v.to(device) for k, v in batch.items()}
            outputs = model(**inputs)
            loss = loss_fn(outputs.logits, labels)
            total_loss += float(loss.item()) * len(labels)
            all_logits.append(outputs.logits.detach().cpu().numpy())
            all_labels.append(labels.detach().cpu().numpy())

    logits_np = np.vstack(all_logits)
    labels_np = np.concatenate(all_labels)
    preds_np = np.argmax(logits_np, axis=1)
    macro_f1 = float(f1_score(labels_np, preds_np, average="macro", zero_division=0))
    avg_loss = total_loss / max(1, len(labels_np))
    return avg_loss, macro_f1, logits_np, labels_np


def train(
    model_name: str = "microsoft/deberta-v3-small",
    epochs: int = 3,
    batch_size: int = 8,
    grad_accum: int = 2,
    lr: float = 2e-5,
    weight_decay: float = 0.01,
    label_smoothing: float = 0.05,
    max_length: int = 128,
    patience: int = 2,
    seed: int = 42,
) -> dict[str, Any]:
    set_seed(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    use_amp = device == "cuda"

    train_df = pd.read_parquet(PROC_DIR / "humaid_train.parquet")
    val_df = pd.read_parquet(PROC_DIR / "humaid_val.parquet")

    label_names = sorted(train_df["label"].unique().tolist())
    label2id = {lbl: idx for idx, lbl in enumerate(label_names)}
    id2label = {idx: lbl for idx, lbl in enumerate(label_names)}

    tokenizer = AutoTokenizer.from_pretrained(model_name)
    collator = DataCollatorWithPadding(tokenizer=tokenizer)

    train_ds = TextDataset(
        train_df["text"].tolist(),
        [label2id[l] for l in train_df["label"]],
        tokenizer,
        max_length=max_length,
    )
    val_ds = TextDataset(
        val_df["text"].tolist(),
        [label2id[l] for l in val_df["label"]],
        tokenizer,
        max_length=max_length,
    )

    train_loader = DataLoader(train_ds, batch_size=batch_size, shuffle=True, collate_fn=collator, pin_memory=use_amp)
    val_loader = DataLoader(val_ds, batch_size=batch_size * 2, shuffle=False, collate_fn=collator, pin_memory=use_amp)

    model = AutoModelForSequenceClassification.from_pretrained(
        model_name,
        num_labels=len(label_names),
        id2label=id2label,
        label2id=label2id,
        hidden_dropout_prob=0.2,
        attention_probs_dropout_prob=0.2,
    )
    model.to(device)

    class_weights = compute_class_weights([label2id[l] for l in train_df["label"]], len(label_names)).to(device)
    loss_fn = torch.nn.CrossEntropyLoss(weight=class_weights, label_smoothing=label_smoothing)

    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=weight_decay)
    total_steps = max(1, (len(train_loader) // grad_accum) * epochs)
    scheduler = get_linear_schedule_with_warmup(
        optimizer,
        num_warmup_steps=int(0.1 * total_steps),
        num_training_steps=total_steps,
    )
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    CANDIDATE_DIR.mkdir(parents=True, exist_ok=True)
    best_val_f1 = -1.0
    no_improve = 0
    history: list[dict[str, Any]] = []
    start_time = time.perf_counter()
    peak_vram_mb = 0.0

    for epoch in range(1, epochs + 1):
        model.train()
        running_loss = 0.0
        optimizer.zero_grad()

        for step, batch in enumerate(train_loader, start=1):
            labels = batch.pop("labels").to(device)
            inputs = {k: v.to(device) for k, v in batch.items()}
            with torch.amp.autocast("cuda", enabled=use_amp):
                outputs = model(**inputs)
                loss = loss_fn(outputs.logits, labels) / grad_accum
            scaler.scale(loss).backward()
            running_loss += float(loss.item()) * grad_accum

            if step % grad_accum == 0 or step == len(train_loader):
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(optimizer)
                scaler.update()
                optimizer.zero_grad()
                scheduler.step()

        if use_amp:
            peak_vram_mb = max(peak_vram_mb, torch.cuda.max_memory_allocated() / (1024 * 1024))

        val_loss, val_f1, val_logits, val_labels = evaluate_loop(model, val_loader, device, loss_fn)
        train_loss = running_loss / max(1, len(train_loader))
        epoch_rec = {
            "epoch": epoch,
            "train_loss": round(train_loss, 4),
            "val_loss": round(val_loss, 4),
            "val_macro_f1": round(val_f1, 4),
        }
        history.append(epoch_rec)
        print(json.dumps(epoch_rec))

        if val_f1 > best_val_f1:
            best_val_f1 = val_f1
            no_improve = 0
            model.save_pretrained(str(CANDIDATE_DIR))
            tokenizer.save_pretrained(str(CANDIDATE_DIR))
            cal = TemperatureScaler().fit(val_logits, val_labels)
            best_cal = cal.__dict__
        else:
            no_improve += 1
            if no_improve >= patience:
                print(f"Early stopping triggered at epoch {epoch}")
                break

    duration_sec = round(time.perf_counter() - start_time, 2)
    metadata = {
        "experiment_id": f"deberta_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}",
        "model_name": model_name,
        "model_version": "deberta_v3_small_humaid_v1",
        "device": device,
        "cuda_version": torch.version.cuda,
        "peak_vram_mb": round(peak_vram_mb, 2),
        "epochs_completed": len(history),
        "max_epochs": epochs,
        "batch_size": batch_size,
        "grad_accum": grad_accum,
        "learning_rate": lr,
        "weight_decay": weight_decay,
        "label_smoothing": label_smoothing,
        "max_length": max_length,
        "seed": seed,
        "best_val_macro_f1": round(best_val_f1, 4),
        "temperature": best_cal["temperature"],
        "calibration": best_cal,
        "training_duration_sec": duration_sec,
        "history": history,
        "label2id": label2id,
        "promoted": False,
    }
    (CANDIDATE_DIR / "training_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (EXP_DIR / "metrics" / "deberta_train_metrics.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return metadata


if __name__ == "__main__":
    res = train()
    print(json.dumps(res, indent=2))
