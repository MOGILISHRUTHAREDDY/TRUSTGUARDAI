"""Load checksummed model bundles from the configured local artifact store."""
from pathlib import Path

from ml.datasets import checksum

TRUSTED_TYPES = {"numpy.dtype", "scipy.sparse._csr.csr_matrix"}
CANDIDATE_TYPES = {
    "Random Forest": {"sklearn.tree._tree.Tree"},
    "XGBoost": {"ml.boosting.FoldWeightedXGBClassifier", "xgboost.core.Booster"},
}


def checked_file(bundle: Path, relative: str, digest: str) -> Path:
    path = bundle / relative
    if not path.resolve().is_relative_to(bundle.resolve()) or checksum(path) != digest:
        raise ValueError("Invalid artifact path or checksum")
    return path


def load_skops(path, allowed=()):
    import skops.io as skops

    unknown = set(skops.get_untrusted_types(file=path))
    if unknown - (TRUSTED_TYPES | set(allowed)):
        raise ValueError("Artifact contains unexpected types")
    return skops.load(path, trusted=sorted(unknown))


def load_candidate(bundle, manifest, name):
    stem = name.lower().replace(" ", "-")
    relative = stem + ".skops"
    files = manifest["candidate_files_sha256"]
    model = load_skops(checked_file(bundle, relative, files[relative]), CANDIDATE_TYPES[name])
    if name == "XGBoost" and "pipeline" not in model:
        from sklearn.pipeline import Pipeline
        from xgboost import XGBClassifier

        native = stem + ".ubj"
        classifier = XGBClassifier(n_jobs=1)
        classifier.load_model(checked_file(bundle, native, files[native]))
        model["pipeline"] = Pipeline([("features", model["features"]), ("classifier", classifier)])
    if name == "XGBoost":
        model["pipeline"].named_steps["classifier"].get_booster().set_param({"nthread": 1})
    return model


class Transformer:
    def __init__(self, bundle, manifest):
        import torch
        from transformers import AutoTokenizer, DistilBertForSequenceClassification

        files = manifest["files_sha256"]
        required = {"calibrator.skops", "checkpoint/config.json", "checkpoint/model.safetensors",
                    "checkpoint/tokenizer.json", "checkpoint/tokenizer_config.json"}
        actual = {"calibrator.skops", *(f"checkpoint/{path.name}" for path in (bundle / "checkpoint").iterdir())}
        if not required <= files.keys() or actual != files.keys():
            raise ValueError("Incomplete or unexpected transformer files")
        for relative, digest in files.items():
            checked_file(bundle, relative, digest)
        torch.set_num_threads(2)
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(bundle / "checkpoint", local_files_only=True,
                                                       trust_remote_code=False)
        self.model = DistilBertForSequenceClassification.from_pretrained(
            bundle / "checkpoint", local_files_only=True, use_safetensors=True, attn_implementation="eager",
        ).eval()
        self.calibrator = load_skops(bundle / "calibrator.skops")
        self.max_length = manifest["models"][0]["params"]["max_length"]

    def probabilities(self, texts):
        tokens = self.tokenizer(list(texts), padding=True, truncation=True, max_length=self.max_length,
                                return_token_type_ids=False, return_tensors="pt")
        with self.torch.inference_mode():
            logits = self.model(**tokens).logits
        return self.calibrator.predict_proba((logits[:, 1] - logits[:, 0]).numpy().reshape(-1, 1))[:, 1]

    def explain(self, text):
        import numpy as np

        from backend.explain import coalitions, grouped_attribution

        tokens = self.tokenizer(text, truncation=True, max_length=self.max_length,
                                return_special_tokens_mask=True, return_token_type_ids=False,
                                return_tensors="pt")
        positions = np.flatnonzero(~tokens.pop("special_tokens_mask")[0].numpy().astype(bool))
        if not len(positions):
            return {}
        groups = np.array_split(positions, min(5, len(positions)))
        masks = coalitions(len(groups))
        ids = tokens["input_ids"].repeat(len(masks), 1)
        labels = []
        for index, group in enumerate(groups):
            ids[np.ix_(~masks[:, index], group)] = self.tokenizer.mask_token_id
            labels.append(f"Token {group[0]}" if len(group) == 1 else f"Tokens {group[0]}–{group[-1]}")
        with self.torch.inference_mode():
            logits = self.model(input_ids=ids, attention_mask=tokens["attention_mask"].expand_as(ids)).logits
        return grouped_attribution(labels, (logits[:, 1] - logits[:, 0]).numpy(),
                                   "Grouped SHAP vs. masked input tokens (raw log-odds)")
