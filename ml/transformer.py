"""Fine-tune DistilBERT on the versioned SMS benchmark."""

import argparse
import hashlib
import json
import math
import os
import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

MODEL_ID = "distilbert/distilbert-base-uncased"
REVISION = "12040accade4e8a0f71eabdb258fecc2e7e948be"
MODEL_NAME = "DistilBERT"


def _require_matching_protocol(baseline: dict, transformer: dict) -> None:
    if not isinstance(baseline, dict) or not isinstance(transformer, dict):
        raise ValueError("Comparison requires two benchmark manifests.")
    for key in ("dataset", "dataset_sha256", "protocol", "size", "split_sha256", "threshold"):
        if baseline.get(key) is None or baseline[key] != transformer.get(key):
            raise ValueError(f"The benchmark manifests must have matching {key} values.")


def merge_comparison(baseline: dict, transformer: dict) -> dict:
    """Return a comparison report only when both measurements share the evaluation protocol."""
    _require_matching_protocol(baseline, transformer)
    rows = baseline.get("models")
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise ValueError("The baseline must contain measured model rows.")
    if any(row.get("name") == MODEL_NAME for row in rows):
        raise ValueError("The baseline already contains a DistilBERT result.")
    transformer_rows = transformer.get("models")
    version = transformer.get("version")
    if (
        not isinstance(transformer_rows, list)
        or len(transformer_rows) != 1
        or not isinstance(transformer_rows[0], dict)
        or transformer_rows[0].get("name") != MODEL_NAME
        or not isinstance(version, str)
        or not version
    ):
        raise ValueError("The transformer manifest must contain a versioned DistilBERT result.")
    return {**baseline, "models": [*rows, {**transformer_rows[0], "version": version}]}


def train(args: argparse.Namespace) -> Path:
    # cuBLAS reads this setting when CUDA is initialized.
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    try:
        import torch
        import transformers
        from transformers import AutoTokenizer, DistilBertForSequenceClassification
    except ImportError as exc:
        raise SystemExit(f"Install the optional PyTorch and Transformers dependencies. {exc}") from exc

    import numpy as np
    import skops.io as sio
    from sklearn.linear_model import LogisticRegression

    from ml.datasets import acquire, checksum
    from ml.training import SEED, THRESHOLD, atomic_json, evaluate, partitions, prepare

    if args.device == "cuda" and not torch.cuda.is_available():
        raise SystemExit("CUDA is unavailable. Use --device cpu or a CUDA-enabled PyTorch installation.")
    torch.set_num_threads(args.threads)
    torch.manual_seed(SEED)
    torch.use_deterministic_algorithms(True)
    device = torch.device(args.device)

    archive = acquire("sms", args.data)
    digest = checksum(archive)
    texts, labels, groups, quality = prepare("sms", archive, None)
    parts = partitions(texts, labels, groups)
    train_idx, cal_idx, test_idx = parts
    split_bytes = "\n".join(",".join(map(str, part)) for part in parts).encode()
    version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-" + digest[:8]
    manifest = {
        "version": version,
        "dataset": "sms",
        "dataset_sha256": digest,
        "protocol": f"grouped-v1-{SEED}-{len(labels)}-{digest[:12]}",
        "split_sha256": hashlib.sha256(split_bytes).hexdigest(),
        "size": len(labels),
        "positives": int(labels.sum()),
        "quality": quality,
        "split": {
            name: {"count": len(part), "positive": int(labels[part].sum()), "groups": len(set(groups[part]))}
            for name, part in zip(("train", "calibration", "test"), parts)
        },
        "threshold": THRESHOLD,
    }
    baseline = None
    if args.compare_to:
        baseline = json.loads(args.compare_to.read_text(encoding="utf-8"))
        _require_matching_protocol(baseline, manifest)

    source_options = {"revision": REVISION, "local_files_only": args.local_files_only}
    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, trust_remote_code=False, **source_options)
    model = DistilBertForSequenceClassification.from_pretrained(
        MODEL_ID, num_labels=2, id2label={0: "ham", 1: "spam"}, label2id={"ham": 0, "spam": 1},
        use_safetensors=True, attn_implementation="eager", **source_options,
    ).to(device)
    if args.freeze_blocks:
        model.distilbert.embeddings.requires_grad_(False)
        for block in model.distilbert.transformer.layer[:args.freeze_blocks]:
            block.requires_grad_(False)

    def tokenize(indices, batch_device):
        return tokenizer(
            texts[indices].tolist(), padding=True, truncation=True,
            max_length=args.max_length, return_token_type_ids=False, return_tensors="pt",
        ).to(batch_device)

    def log_odds(indices, batch_device):
        scores = []
        with torch.inference_mode():
            for start in range(0, len(indices), args.batch_size):
                batch = indices[start:start + args.batch_size]
                logits = model(**tokenize(batch, batch_device)).logits
                scores.append((logits[:, 1] - logits[:, 0]).cpu().numpy())
        return np.concatenate(scores).reshape(-1, 1)

    train_counts = np.bincount(labels[train_idx], minlength=2)
    weights = torch.tensor(len(train_idx) / (2 * train_counts), dtype=torch.float32, device=device)
    loss_fn = torch.nn.CrossEntropyLoss(weight=weights)
    optimizer = torch.optim.AdamW(
        (parameter for parameter in model.parameters() if parameter.requires_grad), lr=args.learning_rate,
    )
    rng = np.random.default_rng(SEED)
    print(f"Fine-tuning {MODEL_NAME} on {len(train_idx)} grouped SMS rows using {device}.", flush=True)
    started = time.perf_counter()
    model.train()
    if args.freeze_blocks:
        model.distilbert.embeddings.eval()
        for block in model.distilbert.transformer.layer[:args.freeze_blocks]:
            block.eval()
    for epoch in range(args.epochs):
        order = rng.permutation(train_idx)
        running_loss = 0.0
        for start in range(0, len(order), args.batch_size):
            batch = order[start:start + args.batch_size]
            expected = torch.as_tensor(labels[batch], dtype=torch.long, device=device)
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(**tokenize(batch, device)).logits, expected)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            running_loss += loss.detach().item() * len(batch)
        print(f"Epoch {epoch + 1}/{args.epochs} train loss={running_loss / len(order):.4f}", flush=True)

    model.eval()
    calibrator = LogisticRegression(C=10000, max_iter=500).fit(log_odds(cal_idx, device), labels[cal_idx])
    duration = time.perf_counter() - started
    probabilities = calibrator.predict_proba(log_odds(test_idx, device))[:, 1]
    metrics = evaluate(labels[test_idx], probabilities)

    # Measure tokenization, inference and calibration on CPU, as in the classical benchmark.
    cpu = torch.device("cpu")
    model.to(cpu)
    calibrator.predict_proba(log_odds(test_idx[:1], cpu))
    timings = []
    for index in test_idx[:100]:
        before = time.perf_counter()
        calibrator.predict_proba(log_odds([index], cpu))
        timings.append((time.perf_counter() - before) * 1000)
    params = {
        "checkpoint": MODEL_ID, "revision": REVISION, "seed": SEED, "epochs": args.epochs,
        "batch_size": args.batch_size, "max_length": args.max_length, "learning_rate": args.learning_rate,
        "frozen_blocks": args.freeze_blocks, "training_device": args.device, "latency_device": "cpu",
        "cpu_threads": args.threads, "machine": f"{platform.system()} {platform.machine()}",
        "class_weighting": "balanced training counts", "calibration": "sigmoid on held-out log-odds",
        "torch": torch.__version__, "transformers": transformers.__version__,
    }
    metrics.update(
        name=MODEL_NAME, version=version, params=params, train_seconds=duration,
        latency_ms_p50=float(np.median(timings)), latency_ms_p95=float(np.percentile(timings, 95)),
    )
    manifest["models"] = [metrics]
    comparison = merge_comparison(baseline, manifest) if baseline is not None else None

    base = args.output / "sms-distilbert"
    base.mkdir(parents=True, exist_ok=True)
    destination = base / version
    with TemporaryDirectory(prefix=".training-", dir=base) as temporary:
        staging = Path(temporary)
        bundle = staging / "bundle"
        checkpoint = bundle / "checkpoint"
        model.save_pretrained(checkpoint, safe_serialization=True)
        tokenizer.save_pretrained(checkpoint)
        calibrator_path = bundle / "calibrator.skops"
        sio.dump(calibrator, calibrator_path)
        manifest["files_sha256"] = {
            path.relative_to(bundle).as_posix(): checksum(path)
            for path in sorted([calibrator_path, *checkpoint.iterdir()])
            if path.is_file()
        }
        atomic_json(bundle / "manifest.json", manifest)
        if comparison is not None:
            atomic_json(bundle / "comparison.json", comparison)
        os.replace(bundle, destination)
        atomic_json(staging / "active.json", {"version": version})
        os.replace(staging / "active.json", base / "active.json")

    if args.mlflow:
        import mlflow

        mlflow.set_tracking_uri(args.mlflow)
        mlflow.set_experiment("truthlens-sms")
        with mlflow.start_run(run_name=f"{MODEL_NAME} {version}"):
            mlflow.log_params({
                "model": MODEL_NAME, "version": version, "dataset_sha256": digest,
                "protocol": manifest["protocol"], "split_sha256": manifest["split_sha256"], **params,
            })
            mlflow.log_metrics({key: val for key, val in metrics.items() if isinstance(val, (int, float))})
            mlflow.log_artifacts(str(destination))
    print(f"SMS {MODEL_NAME} test F1={metrics['f1']:.4f} AP={metrics['pr_auc']:.4f} | {destination}", flush=True)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/raw"))
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    parser.add_argument("--compare-to", type=Path, help="Classical SMS manifest for a matched comparison report.")
    parser.add_argument("--local-files-only", action="store_true", help="Load the pinned checkpoint from the local cache.")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--max-length", type=int, default=96)
    parser.add_argument("--learning-rate", type=float, default=3e-5)
    parser.add_argument("--freeze-blocks", type=int, choices=range(6), default=4,
                        help="Freeze this many input blocks and the embeddings, or use 0 to fine-tune all parameters.")
    parser.add_argument("--threads", type=int, default=4, help="PyTorch CPU thread count for training and latency measurement.")
    parser.add_argument("--mlflow", help="Tracking URI, for example sqlite:///mlflow.db")
    args = parser.parse_args()
    if min(args.epochs, args.batch_size, args.threads) < 1:
        parser.error("--epochs, --batch-size, and --threads must be positive")
    if not 8 <= args.max_length <= 512:
        parser.error("--max-length must be between 8 and 512")
    if not math.isfinite(args.learning_rate) or args.learning_rate <= 0:
        parser.error("--learning-rate must be finite and positive")
    train(args)


if __name__ == "__main__":
    main()
