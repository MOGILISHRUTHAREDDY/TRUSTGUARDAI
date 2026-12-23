"""Produce dataset diagnostics without displaying raw training inputs."""
import argparse
import json
from pathlib import Path

import numpy as np

from ml.datasets import acquire, checksum
from ml.training import atomic_json, partitions, prepare


def quantiles(values):
    return {label: round(float(value), 4) for label, value in zip(
        ("p10", "median", "p90"), np.percentile(values, [10, 50, 90]),
    )}


def explore(kind, archive, limit):
    features, labels, groups, counts = prepare(kind, archive, limit)
    train, calibration, test = partitions(features, labels, groups)
    _, group_sizes = np.unique(groups, return_counts=True)
    protocol_groups = [set(groups[part]) for part in (train, calibration, test)]
    stats = {}
    for label in (0, 1):
        selected = labels == label
        if kind == "sms":
            values = features[selected]
            stats[str(label)] = {
                "message_length": quantiles([len(value) for value in values]),
                "message_words": quantiles([len(value.split()) for value in values]),
            }
        else:
            stats[str(label)] = {column: quantiles(features.loc[selected, column]) for column in features.columns}
        stats[str(label)]["count"] = int(selected.sum())
    return {
        "dataset": kind, "sha256": checksum(archive), "input_quality": counts,
        "retained_rows": len(labels), "distinct_groups": len(group_sizes),
        "largest_group": int(group_sizes.max()),
        "train_rows": len(train), "calibration_rows": len(calibration), "test_rows": len(test),
        "group_leakage": sum(map(len, protocol_groups)) != len(set.union(*protocol_groups)),
        "by_label": stats,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["sms", "urls"])
    parser.add_argument("--data", type=Path, default=Path("data/raw"))
    parser.add_argument("--url-limit", type=int, default=24000)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.url_limit < 0:
        parser.error("--url-limit must be nonnegative")
    result = explore(args.kind, acquire(args.kind, args.data), args.url_limit)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(args.output, result)
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
