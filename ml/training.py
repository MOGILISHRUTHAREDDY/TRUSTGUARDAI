"""Fit comparable classical benchmarks and publish a versioned serving bundle."""
import argparse
import hashlib
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import pandas as pd
import skops.io as sio
from scipy.special import logit
from sklearn.calibration import calibration_curve
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.datasets import acquire, acquire_email, checksum, dataset_digest, records
from ml.features import domain_group, extract_urls, normalize, url_features

SEED = 42
THRESHOLD = 0.5


def sms_groups(texts):
    templates = [re.sub(r"\d+", "0", normalize(text)) for text in texts]
    matrix = TfidfVectorizer(analyzer="char", ngram_range=(3, 4), dtype=np.float32).fit_transform(templates)
    roots = list(range(len(texts)))

    def root(index):
        while index != roots[index]:
            roots[index] = roots[roots[index]]
            index = roots[index]
        return index

    seen = {}
    for index, template in enumerate(templates):
        roots[index] = seen.setdefault(template, index)
    for start in range(0, len(texts), 128):
        similarities = (matrix[start:start + 128] @ matrix.T).tocoo()
        for left, right in zip(similarities.row[similarities.data >= 0.85], similarities.col[similarities.data >= 0.85]):
            if start + left < right:
                roots[root(right)] = root(start + left)
    return np.array([root(i) for i in range(len(texts))])


def prepare(kind, archive, limit):
    unique = {}
    conflicts = set()
    counts = {"usable_rows": 0, "duplicates": 0, "conflicting_keys": 0, "invalid_urls": 0}
    for value, label in records(kind, archive):
        counts["usable_rows"] += 1
        if kind == "urls":
            try:
                key = value.strip().split("#", 1)[0]
                group = domain_group(key)
            except ValueError:
                counts["invalid_urls"] += 1
                continue
        else:
            key, group = normalize(value), ""
        if key in unique:
            counts["duplicates"] += 1
            if unique[key][1] != label:
                conflicts.add(key)
        else:
            unique[key] = (key, label, group)
    counts["conflicting_keys"] = len(conflicts)
    rows = [row for key, row in unique.items() if key not in conflicts]
    if kind == "urls" and limit and len(rows) > limit:
        picks = np.random.default_rng(SEED).choice(len(rows), limit, replace=False)
        rows = [rows[i] for i in sorted(picks)]
    values, labels, groups = zip(*rows)
    features = np.asarray(values) if kind != "urls" else pd.DataFrame(map(url_features, values))
    if kind == "email":
        groups = sms_groups([value[:1000] for value in values])
    elif kind == "sms":
        groups = sms_groups(values)
    else:
        groups = np.array(groups)
    return features, np.array(labels), groups, counts


def partitions(features, labels, groups):
    outer = StratifiedGroupKFold(5, shuffle=True, random_state=SEED)
    remaining, test = next(outer.split(features, labels, groups))
    inner = StratifiedGroupKFold(4, shuffle=True, random_state=SEED + 1)
    train, calibration = next(inner.split(take(features, remaining), labels[remaining], groups[remaining]))
    result = remaining[train], remaining[calibration], test
    if any(len(np.unique(labels[part])) != 2 for part in result):
        raise ValueError("Each grouped partition must contain both labels. Use more labeled groups or a larger sample.")
    return result


def take(features, index):
    return features.iloc[index] if isinstance(features, pd.DataFrame) else features[index]


def models(kind, requested):
    available = {
        "Logistic Regression": (LogisticRegression(max_iter=1000, class_weight="balanced"), {"classifier__C": [0.3, 1, 3]}),
        "Random Forest": (RandomForestClassifier(n_estimators=100, class_weight="balanced_subsample", n_jobs=2, random_state=SEED),
                          {"classifier__max_depth": [12, 24]}),
    }
    if "xgb" in requested:
        from ml.boosting import FoldWeightedXGBClassifier

        available["XGBoost"] = (
            FoldWeightedXGBClassifier(n_estimators=100, tree_method="hist", n_jobs=2, random_state=SEED),
            {"classifier__max_depth": [3, 6]},
        )
    for name, (model, grid) in available.items():
        if name == "Random Forest" and "rf" not in requested:
            continue
        if kind != "urls":
            transform = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, max_features=20000)
        else:
            transform = StandardScaler()
        yield name, Pipeline([("features", transform), ("classifier", model)]), grid


def raw_scores(model, features):
    return logit(np.clip(model.predict_proba(features)[:, 1], 1e-6, 1 - 1e-6)).reshape(-1, 1)


def evaluate(labels, probabilities):
    predictions = probabilities >= THRESHOLD
    tn, fp, fn, tp = confusion_matrix(labels, predictions, labels=[0, 1]).ravel()
    edges = np.minimum((probabilities * 10).astype(int), 9)
    ece = sum(
        mask.mean() * abs(probabilities[mask].mean() - labels[mask].mean())
        for i in range(10) if (mask := edges == i).any()
    )
    observed, predicted = calibration_curve(labels, probabilities, n_bins=10)
    examples = []
    for case, mask in (("false positive", (labels == 0) & predictions),
                       ("false negative", (labels == 1) & ~predictions)):
        for index in sorted(np.flatnonzero(mask), key=lambda i: abs(probabilities[i] - 0.5), reverse=True)[:3]:
            examples.append({"case": case, "test_row": int(index), "probability": float(probabilities[index])})
    return {
        "accuracy": accuracy_score(labels, predictions),
        "precision": precision_score(labels, predictions, zero_division=0),
        "recall": recall_score(labels, predictions, zero_division=0),
        "f1": f1_score(labels, predictions, zero_division=0),
        "roc_auc": roc_auc_score(labels, probabilities),
        "pr_auc": average_precision_score(labels, probabilities),
        "fpr": float(fp / (fp + tn)),
        "fnr": float(fn / (fn + tp)),
        "ece": float(ece),
        "brier": brier_score_loss(labels, probabilities),
        "confusion_matrix": [[int(tn), int(fp)], [int(fn), int(tp)]],
        "per_class": classification_report(labels, predictions, labels=[0, 1], output_dict=True, zero_division=0),
        "calibration": [{"predicted": float(p), "observed": float(o)} for p, o in zip(predicted, observed)],
        "errors": examples,
    }


def atomic_json(path, value):
    data = json.dumps(value, indent=2, allow_nan=False) + "\n"
    with NamedTemporaryFile(dir=path.parent, prefix=f"{path.stem}-", suffix=".tmp", mode="w",
                            encoding="utf-8", delete=False) as pending:
        staging = Path(pending.name)
        pending.write(data)
    try:
        staging.chmod(0o644)
        os.replace(staging, path)
    finally:
        staging.unlink(missing_ok=True)


def annotate_errors(features, errors, kind):
    """Add structural context without persisting messages or live URLs."""
    for case in errors:
        index = case["test_row"]
        if kind != "urls":
            text = str(features[index])
            case["characteristics"] = {
                "character_count": len(text), "word_count": len(text.split()),
                "has_visible_url": bool(extract_urls(text)), "digit_count": sum(char.isdigit() for char in text),
            }
        else:
            columns = ["length", "subdomains", "https", "keyword_count", "query_parameters", "ip_address"]
            case["characteristics"] = {key: int(features.iloc[index][key]) for key in columns}


def train(args):
    archive = acquire_email(args.data) if args.kind == "email" else acquire(args.kind, args.data)
    digest = dataset_digest(args.kind, archive)
    features, labels, groups, counts = prepare(args.kind, archive, args.url_limit)
    train_idx, cal_idx, test_idx = partitions(features, labels, groups)
    train_x, cal_x, test_x = (take(features, part) for part in (train_idx, cal_idx, test_idx))
    protocol = f"grouped-v1-{SEED}-{len(labels)}-{digest[:12]}"
    fingerprint = hashlib.sha256("\n".join(",".join(map(str, part)) for part in (train_idx, cal_idx, test_idx)).encode()).hexdigest()
    version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "-" + digest[:8]
    destination = args.output / args.kind / version
    destination.mkdir(parents=True)
    results = []
    manifest = {"version": version, "dataset_sha256": digest, "dataset": args.kind, "protocol": protocol,
                "split_sha256": fingerprint, "size": len(labels), "positives": int(labels.sum()), "quality": counts,
                "split": {name: {"count": len(part), "positive": int(labels[part].sum()),
                                 "groups": len(set(groups[part]))}
                          for name, part in zip(("train", "calibration", "test"), (train_idx, cal_idx, test_idx))},
                "threshold": THRESHOLD, "models": results, "serving_model": "Logistic Regression"}
    if args.mlflow:
        import mlflow

        mlflow.set_tracking_uri(args.mlflow)
        mlflow.set_experiment(f"truthlens-{args.kind}")
    for name, pipeline, grid in models(args.kind, args.models):
        started = time.perf_counter()
        search = GridSearchCV(pipeline, grid, scoring="average_precision", n_jobs=1,
                              cv=StratifiedGroupKFold(3, shuffle=True, random_state=SEED + 2), error_score="raise")
        search.fit(train_x, labels[train_idx], groups=groups[train_idx])
        fitted = search.best_estimator_
        calibrator = LogisticRegression(C=10000, max_iter=500).fit(raw_scores(fitted, cal_x), labels[cal_idx])
        duration = time.perf_counter() - started
        probabilities = calibrator.predict_proba(raw_scores(fitted, test_x))[:, 1]
        timings = []
        for i in range(min(100, len(test_idx))):
            row = take(test_x, [i])
            before = time.perf_counter()
            calibrator.predict_proba(raw_scores(fitted, row))
            timings.append((time.perf_counter() - before) * 1000)
        metrics = evaluate(labels[test_idx], probabilities)
        annotate_errors(test_x, metrics["errors"], args.kind)
        metrics.update(name=name, train_seconds=duration, latency_ms_p50=float(np.median(timings)),
                       latency_ms_p95=float(np.percentile(timings, 95)), cv_pr_auc=float(search.best_score_), params=search.best_params_)
        results.append(metrics)
        stem = name.lower().replace(" ", "-")
        model_path = destination / f"{stem}.skops"
        auxiliary = None
        if name == "XGBoost":
            auxiliary = destination / f"{stem}.ubj"
            fitted.named_steps["classifier"].save_model(auxiliary)
            sio.dump({"features": fitted.named_steps["features"], "calibrator": calibrator}, model_path)
        else:
            sio.dump({"pipeline": fitted, "calibrator": calibrator}, model_path)
        metric_path = model_path.with_suffix(".json")
        atomic_json(metric_path, metrics)
        if args.mlflow:
            with mlflow.start_run(run_name=f"{name} {version}"):
                mlflow.log_params({"model": name, "protocol": protocol, "split_sha256": fingerprint,
                                   "dataset_sha256": digest, "version": version, **search.best_params_})
                mlflow.log_metrics({key: val for key, val in metrics.items() if isinstance(val, (int, float))})
                mlflow.log_artifact(str(metric_path))
                mlflow.log_artifact(str(model_path))
                if auxiliary:
                    mlflow.log_artifact(str(auxiliary))
        if name == "Logistic Regression":
            reference = {}
            if args.kind == "urls":
                reference = {column: {"mean": float(train_x[column].mean()), "std": float(train_x[column].std(ddof=0))}
                             for column in train_x}
            manifest.update(artifact_sha256=checksum(model_path), reference=reference)
        print(f"{args.kind} {name}: test F1={metrics['f1']:.4f} AP={metrics['pr_auc']:.4f}", flush=True)
    manifest["candidate_files_sha256"] = {
        path.name: checksum(path) for path in sorted(destination.iterdir())
        if path.suffix in {".skops", ".ubj"} and path.stem != "logistic-regression"
    }
    atomic_json(destination / "manifest.json", manifest)
    atomic_json(destination.parent / "active.json", {"version": version})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["sms", "urls", "email"])
    parser.add_argument("--models", nargs="+", choices=["lr", "rf", "xgb"], default=["lr", "rf"])
    parser.add_argument("--url-limit", type=int, default=24000, help="Set zero to use the entire usable dataset.")
    parser.add_argument("--data", type=Path, default=Path("data/raw"))
    parser.add_argument("--output", type=Path, default=Path("artifacts"))
    parser.add_argument("--mlflow", help="Tracking URI, for example sqlite:///mlflow.db")
    args = parser.parse_args()
    if args.url_limit < 0:
        parser.error("--url-limit must be nonnegative")
    train(args)


if __name__ == "__main__":
    main()
