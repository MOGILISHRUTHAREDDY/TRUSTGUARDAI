"""Link an immutable evaluation bundle to its finished MLflow runs."""
import argparse
import json
import math
from pathlib import Path

from ml.datasets import checksum


def link_manifest(uri: str, path: Path):
    from mlflow import MlflowClient

    manifest = json.loads(path.read_text())
    client = MlflowClient(tracking_uri=uri)
    experiment = client.get_experiment_by_name(f"truthlens-{manifest['dataset']}")
    if experiment is None:
        raise ValueError("Tracking database has no experiment for this dataset")
    runs = client.search_runs([experiment.experiment_id], filter_string="attributes.status = 'FINISHED'")
    by_name = {run.info.run_name: run for run in runs}
    matched = []
    version = manifest["version"]
    digest = checksum(path)
    for row in manifest["models"]:
        run = by_name.get(f"{row['name']} {version}")
        keys = ("version", "dataset_sha256", "split_sha256", "protocol")
        if run is None or any(run.data.params.get(key) != manifest[key] for key in keys):
            raise ValueError(f"Missing finished run with matching provenance for {row['name']}")
        if any(not math.isclose(run.data.metrics.get(key, math.nan), row[key], abs_tol=1e-12)
               for key in ("f1", "pr_auc", "brier", "ece")):
            raise ValueError(f"Tracked metrics differ from the manifest for {row['name']}")
        existing = run.data.tags.get("truthlens.manifest_sha256")
        if existing and existing != digest:
            raise ValueError("A different release manifest is already linked to this run")
        matched.append((run.info.run_id, existing))
    for run_id, existing in matched:
        if existing != digest:
            client.log_artifact(run_id, str(path), artifact_path="release")
            client.set_tag(run_id, "truthlens.bundle_version", version)
            client.set_tag(run_id, "truthlens.manifest_sha256", digest)
    return [run_id for run_id, _ in matched]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uri", required=True)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    print("\n".join(link_manifest(args.uri, args.manifest)))


if __name__ == "__main__":
    main()
