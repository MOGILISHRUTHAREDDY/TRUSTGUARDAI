"""Replay active benchmarks without training and check split provenance."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
from sklearn.model_selection import StratifiedGroupKFold

from backend.models import Registry
from ml.datasets import dataset_digest
from ml.training import SEED, evaluate, partitions, prepare, raw_scores, take

METRICS = ("accuracy", "precision", "recall", "f1", "roc_auc", "pr_auc", "fpr", "fnr", "ece", "brier")


def verify(registry, kind, data, *, include_study=False):
    manifest = registry.manifests[kind]
    archive = data / ("email" if kind == "email" else f"{kind}.zip")
    features, labels, groups, quality = prepare(kind, archive, manifest["size"] if kind == "urls" else 0)
    parts = partitions(features, labels, groups)
    indices = [set(part) for part in parts]
    group_sets = [set(groups[part]) for part in parts]
    if len(set.union(*indices)) != len(labels) or any(
        left & right for sets in (indices, group_sets) for left, right in itertools.combinations(sets, 2)
    ):
        raise ValueError(f"{kind}: grouped partitions overlap or omit rows")
    train_idx, _, test_idx = parts
    train_groups = groups[train_idx]
    cv = StratifiedGroupKFold(3, shuffle=True, random_state=SEED + 2)
    for fit, validation in cv.split(take(features, train_idx), labels[train_idx], train_groups):
        if set(train_groups[fit]) & set(train_groups[validation]):
            raise ValueError(f"{kind}: groups overlap in the training cross-validation folds")
    fingerprint = hashlib.sha256("\n".join(",".join(map(str, part)) for part in parts).encode()).hexdigest()
    split = {name: {"count": len(part), "positive": int(labels[part].sum()), "groups": len(part_groups)}
             for name, part, part_groups in zip(("train", "calibration", "test"), parts, group_sets, strict=True)}
    if (fingerprint != manifest["split_sha256"] or dataset_digest(kind, archive) != manifest["dataset_sha256"]
            or manifest["quality"] != quality or manifest["split"] != split):
        raise ValueError(f"{kind}: reconstructed data provenance differs from manifest")
    assessment = registry.assessments()[kind]
    test = take(features, test_idx)
    measured = {}
    study = {}
    for row in assessment["models"]:
        name = row["name"]
        if name == "DistilBERT":
            if registry.transformer is None:
                raise ValueError("DistilBERT checkpoint could not be loaded")
            probabilities = np.concatenate([registry.transformer.probabilities(test[i:i + 16])
                                            for i in range(0, len(test), 16)])
        else:
            bundle = registry.models[kind] if name == "Logistic Regression" else registry.candidates[kind, name]
            probabilities = bundle["calibrator"].predict_proba(raw_scores(bundle["pipeline"], test))[:, 1]
        metrics = evaluate(labels[test_idx], probabilities)
        if metrics["confusion_matrix"] != row["confusion_matrix"] or any(
            not np.isclose(metrics[key], row[key], atol=1e-5, rtol=0) for key in METRICS
        ):
            raise ValueError(f"{kind} {name}: replay differs from manifest")
        measured[name] = {key: metrics[key] for key in (*METRICS, "confusion_matrix")}
        if include_study:
            from ml.evaluation_study import operating_points

            study[name] = {"version": row.get("version", manifest["version"]),
                           **operating_points(labels[test_idx], probabilities, groups[test_idx])}
    report = {"version": manifest["version"], "split_sha256": fingerprint, "split": split, "models": measured}
    if include_study:
        report["study"] = study
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    parser.add_argument("--data", type=Path, default=Path("data/raw"))
    parser.add_argument("--datasets", nargs="+", choices=["sms", "urls", "email"], default=["sms", "urls", "email"])
    parser.add_argument("--study", action="store_true", help="Include aggregate curves and grouped bootstrap intervals")
    args = parser.parse_args()
    registry = Registry(args.artifacts).load()
    print(json.dumps({kind: verify(registry, kind, args.data, include_study=args.study)
                      for kind in args.datasets}, indent=2))


if __name__ == "__main__":
    main()
