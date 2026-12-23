import hashlib
from io import BytesIO
from zipfile import ZipFile

import numpy as np
import pytest

from ml import datasets
from ml.training import evaluate, partitions, sms_groups


def test_near_duplicates_and_isolation():
    messages = ["Claim your prize now, reply to 123456 immediately",
                "Claim your prize now, reply to 987654 immediately!",
                "Are we meeting at the library tomorrow?"]
    groups = sms_groups(messages)
    assert groups[0] == groups[1] and groups[0] != groups[2]
    repeated_groups = np.repeat(np.arange(100), 2)
    labels = np.repeat(np.arange(100) % 2, 2)
    train, calibration, test = partitions(np.arange(200), labels, repeated_groups)
    assert len(set(train) | set(calibration) | set(test)) == 200
    group_sets = [set(repeated_groups[partition]) for partition in (train, calibration, test)]
    assert len(set.union(*group_sets)) == sum(map(len, group_sets))


def test_held_out_metrics():
    metrics = evaluate(np.array([0, 0, 1, 1]), np.array([0.1, 0.8, 0.2, 0.9]))
    assert metrics["confusion_matrix"] == [[1, 1], [1, 1]]
    assert metrics["fpr"] == metrics["fnr"] == 0.5
    assert [item["case"] for item in metrics["errors"]] == ["false positive", "false negative"]


def test_download_rejects_drift_and_preserves_existing_archive(tmp_path, monkeypatch):
    data = BytesIO()
    with ZipFile(data, "w") as archive:
        archive.writestr("SMSSpamCollection", "ham\tA synthetic example\n")
    payload = data.getvalue()
    monkeypatch.setattr(datasets, "urlopen", lambda *args, **kwargs: BytesIO(payload))
    with pytest.raises(ValueError, match="differs from the pinned benchmark"):
        datasets.acquire("sms", tmp_path)
    assert list(tmp_path.iterdir()) == []

    monkeypatch.setitem(datasets.SOURCE_SHA256, "sms", hashlib.sha256(payload).hexdigest())
    archive = datasets.acquire("sms", tmp_path)
    assert archive.read_bytes() == payload
    archive.write_bytes(b"preserve these changed bytes")
    with pytest.raises(ValueError, match="local archive differs"):
        datasets.acquire("sms", tmp_path)
    assert archive.read_bytes() == b"preserve these changed bytes"
