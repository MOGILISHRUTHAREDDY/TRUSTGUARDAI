"""Evaluate saved URL models against a positive-only campaign archive, offline."""
import argparse
import ast
import csv
import json
from pathlib import Path

import numpy as np

from backend.models import Registry
from ml.datasets import checksum, records
from ml.external_sms import THRESHOLDS
from ml.features import domain_group
from ml.training import SEED

SOURCE_SHA256 = "f23a56037ca3e4d5aceb34536c11c7fff37174f7618ff943e855820f550600a5"
SAMPLE_CAMPAIGNS = 1500


def valid_group(url):
    try:
        return domain_group(url)
    except ValueError:
        return None


def evaluate(path, artifacts):
    if checksum(path) != SOURCE_SHA256:
        raise ValueError("Campaign CSV checksum differs from the reviewed release.")
    reference = {group for value, _ in records("urls", Path("data/raw/urls.zip"))
                 if (group := valid_group(value.strip().split("#", 1)[0]))}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = [(row["campaignID"], row["urls"]) for row in csv.DictReader(handle)]
    rows.sort()
    indices = np.random.default_rng(SEED).choice(len(rows), min(len(rows), SAMPLE_CAMPAIGNS), replace=False)
    chosen = []
    seen = set()
    overlap = 0
    duplicate_domain = 0
    unusable = 0
    # Keep a single URL per campaign. Exclude empty, overlapping and repeated domains.
    for index in indices:
        urls = ast.literal_eval(rows[index][1])
        if not urls or not (group := valid_group(urls[0])):
            unusable += 1
            continue
        if group in reference:
            overlap += 1
        elif group in seen:
            duplicate_domain += 1
        else:
            seen.add(group)
            chosen.append(urls[0])
    registry = Registry(artifacts).load()
    models = registry.available("urls")
    if len(models) != 3:
        raise RuntimeError("External replay requires all three URL models.")
    output = {}
    for model in models:
        predictions = [registry.predict("urls", url, model)["probability"] for url in chosen]
        scores = [score for score in predictions if score is not None]
        output[model] = {"scored": len(scores), "abstained": len(predictions) - len(scores),
                         **{f"flagged_at_{threshold:g}": sum(score >= threshold for score in scores)
                            for threshold in THRESHOLDS}}
    return {"dataset_sha256": SOURCE_SHA256, "campaign_count": len(rows), "sampled": len(indices),
            "unusable": unusable, "reference_domain_overlap": overlap, "duplicate_external_domain": duplicate_domain,
            "included_positive_examples": len(chosen), "models": output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    print(json.dumps(evaluate(args.csv, args.artifacts), indent=2))


if __name__ == "__main__":
    main()
