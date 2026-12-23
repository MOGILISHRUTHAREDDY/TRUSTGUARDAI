"""Serving registry for immutable, local training outputs."""
import json
import logging
import re
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

from backend.artifacts import CANDIDATE_TYPES, Transformer, checked_file, load_candidate, load_skops
from backend.explain import attribution, explain_tabular
from ml.features import normalize, url_features

LOGGER = logging.getLogger("truthlens.models")
VERSION = re.compile(r"^[0-9]{8}T[0-9]{12}Z-[a-f0-9]{8}$")
LOAD_ERRORS = (ImportError, RuntimeError, ValueError, TypeError, KeyError, OSError, BadZipFile)


class Registry:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.models: dict[str, dict[str, Any]] = {}
        self.manifests: dict[str, dict[str, Any]] = {}
        self.candidates: dict[tuple[str, str], dict[str, Any]] = {}
        self.feature_names: dict[str, Any] = {}
        self.transformer = None

    def manifest(self, kind: str):
        directory = self.root / kind
        pointer = directory / "active.json"
        if not pointer.resolve().is_relative_to(self.root):
            raise ValueError("Active pointer escapes configured root")
        version = json.loads(pointer.read_text())["version"]
        if not isinstance(version, str) or not VERSION.fullmatch(version):
            raise ValueError("Invalid local model version")
        bundle = directory / version
        if not bundle.resolve().is_relative_to(self.root):
            raise ValueError("Artifact escapes configured root")
        manifest_path = bundle / "manifest.json"
        if not manifest_path.resolve().is_relative_to(bundle.resolve()):
            raise ValueError("Manifest escapes version directory")
        manifest = json.loads(manifest_path.read_text())
        if manifest["version"] != version:
            raise ValueError("Version mismatch")
        return bundle, manifest

    def load(self):
        for kind in ("sms", "urls", "email"):
            try:
                bundle, manifest = self.manifest(kind)
                if manifest["dataset"] != kind:
                    raise ValueError("Dataset mismatch")
                self.manifests[kind] = manifest
                artifact = checked_file(bundle, "logistic-regression.skops", manifest["artifact_sha256"])
                primary = load_skops(artifact)
                self.feature_names[kind] = primary["pipeline"].named_steps["features"].get_feature_names_out()
                self.models[kind] = primary
            except FileNotFoundError:
                LOGGER.info("missing_model", extra={"modality": kind})
            except LOAD_ERRORS as error:
                LOGGER.warning("model_load_failed", extra={"modality": kind, "error_type": type(error).__name__})
            else:
                for row in manifest["models"]:
                    name = row["name"]
                    if name in CANDIDATE_TYPES:
                        try:
                            self.candidates[kind, name] = load_candidate(bundle, manifest, name)
                        except LOAD_ERRORS as error:
                            LOGGER.warning("candidate_load_failed", extra={"modality": kind, "error_type": type(error).__name__})
        try:
            bundle, manifest = self.manifest("sms-distilbert")
            if manifest["dataset"] != "sms" or manifest["models"][0]["name"] != "DistilBERT":
                raise ValueError("Transformer manifest mismatch")
            self.transformer = Transformer(bundle, manifest)
            self.manifests["sms-distilbert"] = manifest
        except FileNotFoundError:
            pass
        except LOAD_ERRORS as error:
            LOGGER.warning("transformer_load_failed", extra={"error_type": type(error).__name__})
        return self

    def available(self, kind):
        names = [self.manifests[kind]["serving_model"]] if kind in self.models else []
        names.extend(name for dataset, name in self.candidates if dataset == kind)
        if kind == "sms" and self.transformer is not None:
            names.append("DistilBERT")
        return names

    def assessments(self):
        benchmarks = {kind: self.manifests.get(kind) for kind in ("sms", "urls", "email")}
        try:
            _, transformer = self.manifest("sms-distilbert")
            from ml.transformer import merge_comparison

            if benchmarks["sms"]:
                benchmarks["sms"] = merge_comparison(benchmarks["sms"], transformer)
        except (ImportError, OSError, ValueError, TypeError, KeyError):
            pass
        return benchmarks

    def predict(self, kind, value, model=None, explain=False):
        features = url_features(value) if kind == "urls" else None
        result = {"modality": "url" if kind == "urls" else "text", "probability": None,
                  "version": None, "model": None, "status": "model_unavailable", "explanation": []}
        if features is not None:
            result["characteristics"] = features
        if kind == "sms" and model == "DistilBERT" and self.transformer is not None:
            probability = self.transformer.probabilities([normalize(value)])[0]
            manifest = self.manifests["sms-distilbert"]
            return {**result, "probability": round(float(probability), 4), "status": "evaluated",
                    "version": manifest["version"], "model": model,
                    **benchmark_confidence(manifest, model),
                    **(self.transformer.explain(normalize(value)) if explain else {})}
        primary = self.models.get(kind)
        bundle = primary if model in (None, "Logistic Regression") else self.candidates.get((kind, model))
        if bundle is None:
            return result
        import numpy as np
        import pandas as pd
        from scipy.special import logit

        manifest = self.manifests[kind]
        pipeline = bundle["pipeline"]
        preprocessor = pipeline.named_steps["features"]
        classifier = pipeline.named_steps["classifier"]
        if kind == "email":
            value = value[:10000]
        row = [normalize(value)] if kind != "urls" else pd.DataFrame([features], columns=preprocessor.feature_names_in_)
        transformed = preprocessor.transform(row)
        if kind != "urls" and transformed.nnz == 0:
            return {**result, "status": "out_of_vocabulary", "version": manifest["version"],
                    "model": model or manifest["serving_model"]}
        raw = classifier.predict_proba(transformed)[0, 1]
        calibrator = bundle["calibrator"]
        probability = calibrator.predict_proba([[logit(np.clip(raw, 1e-6, 1 - 1e-6))]])[0, 1]
        result.update(benchmark_confidence(manifest, model or manifest["serving_model"]))
        if bundle is not primary:
            return {**result, "probability": round(float(probability), 4), "status": "evaluated",
                    "version": manifest["version"], "model": model,
                    **(explain_tabular(preprocessor, classifier, transformed) if explain else {})}
        weights = classifier.coef_[0]
        feature_names = self.feature_names.get(kind)
        if feature_names is None:
            feature_names = preprocessor.get_feature_names_out()
        if kind != "urls":
            indices = transformed.indices
            names = feature_names[indices]
            contributions = weights[indices] * transformed.data
            method = "Linear SHAP vs. empty TF-IDF (raw log-odds)"
        else:
            # Independent linear SHAP in raw log-odds, with a training-only reference
            # whose mean StandardScaler centers at zero.
            names = feature_names
            contributions = weights * transformed[0]
            method = "Interventional linear SHAP (raw log-odds)"
        baseline = classifier.intercept_[0]
        result.update(
            probability=round(float(probability), 4), version=manifest["version"],
            model=manifest["serving_model"], status="evaluated",
            **attribution(names, contributions, baseline, baseline + contributions.sum(), method),
        )
        return result


def benchmark_confidence(manifest, model):
    test = manifest.get("split", {}).get("test")
    for row in manifest.get("models", []):
        if row["name"] == model and isinstance(test, dict) and {"ece", "brier"} <= row.keys():
            return {"benchmark_confidence": {"test_count": test["count"], "ece": row["ece"], "brier": row["brier"]}}
    return {}
