import pytest


def benchmark_manifests():
    common = {
        "dataset": "sms",
        "dataset_sha256": "archive",
        "protocol": "grouped-v1-42-9-archive",
        "size": 9,
        "split_sha256": "test-membership",
        "threshold": 0.5,
    }
    classical = {
        **common,
        "version": "classical-version",
        "serving_model": "Logistic Regression",
        "models": [{"name": "Logistic Regression", "f1": 0.7}],
    }
    transformer = {
        **common,
        "version": "transformer-version",
        "models": [{"name": "DistilBERT", "f1": 0.8}],
    }
    return classical, transformer


def test_comparison_keeps_serving_manifest_intact():
    from ml.transformer import merge_comparison

    classical, transformer = benchmark_manifests()
    result = merge_comparison(classical, transformer)

    assert [row["name"] for row in result["models"]] == ["Logistic Regression", "DistilBERT"]
    assert result["models"][1]["version"] == "transformer-version"
    assert result["version"] == "classical-version"
    assert result["serving_model"] == "Logistic Regression"
    assert len(classical["models"]) == 1


@pytest.mark.parametrize("field", ["dataset", "dataset_sha256", "protocol", "size", "split_sha256", "threshold"])
def test_comparison_rejects_nonmatching_evaluation(field):
    from ml.transformer import merge_comparison

    classical, transformer = benchmark_manifests()
    transformer[field] = "changed"

    with pytest.raises(ValueError, match=field):
        merge_comparison(classical, transformer)


def test_comparison_requires_split_fingerprint():
    from ml.transformer import merge_comparison

    classical, transformer = benchmark_manifests()
    del classical["split_sha256"]
    del transformer["split_sha256"]

    with pytest.raises(ValueError, match="split_sha256"):
        merge_comparison(classical, transformer)
