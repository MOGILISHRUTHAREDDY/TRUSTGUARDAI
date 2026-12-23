"""Evaluate SMS models on a positive-only external smishing sample."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import numpy as np

from backend.assessment import language_supported
from backend.models import Registry
from ml.datasets import checksum
from ml.features import normalize
from ml.training import SEED, prepare, sms_groups

SOURCE_SHA256 = "d125c394af792faeb2b71b3f7100cad3b4cece02aff78cb4ec1fb9e7db90f230"
LIMIT = 1200
THRESHOLDS = (0.35, 0.5, 0.75)


def evaluate(path, artifacts):
    if checksum(path) != SOURCE_SHA256:
        raise ValueError("External CSV checksum differs from the reviewed release.")
    reference, _, _, _ = prepare("sms", Path("data/raw/sms.zip"), 0)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        texts = {normalize(row["message"]) for row in csv.DictReader(handle)}
    texts.discard("")
    pool = sorted(text for text in texts if 3 <= len(text) <= 1000)
    picks = np.random.default_rng(SEED).choice(len(pool), min(LIMIT, len(pool)), replace=False)
    sampled = [pool[i] for i in picks]
    groups = sms_groups([*reference, *sampled])
    original_groups = set(groups[:len(reference)])
    seen = set()
    shortlisted = []
    overlaps = 0
    for text, group in zip(sampled, groups[len(reference):], strict=True):
        if group in original_groups:
            overlaps += 1
        elif group not in seen:
            seen.add(group)
            shortlisted.append(text)
    registry = Registry(artifacts).load()
    available = registry.available("sms")
    if len(available) != 4:
        raise RuntimeError("External replay requires all four SMS models.")
    outputs = {}
    for model in available:
        counts = Counter()
        for text in shortlisted:
            if not language_supported(text):
                counts["script_gate_abstentions"] += 1
                continue
            score = registry.predict("sms", text, model)["probability"]
            if score is None:
                counts["other_abstentions"] += 1
                continue
            counts["scored"] += 1
            for threshold in THRESHOLDS:
                counts[f"flagged_at_{threshold:g}"] += score >= threshold
        outputs[model] = dict(counts)
    return {"dataset_sha256": SOURCE_SHA256, "normalized_unique_count": len(texts), "eligible_length_count": len(pool),
            "sampled": len(sampled), "overlapping_reference_group": overlaps,
            "external_template_duplicates": len(sampled) - overlaps - len(shortlisted),
            "included_positive_examples": len(shortlisted), "models": outputs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    print(json.dumps(evaluate(args.csv, args.artifacts), indent=2))


if __name__ == "__main__":
    main()
