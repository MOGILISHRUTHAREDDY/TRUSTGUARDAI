import hashlib

import pytest

from scripts.restore_models import restore, verify


def test_restores_only_locked_files_without_overwriting(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "model").write_bytes(b"reviewed")
    (source / "extra").write_bytes(b"local only")
    files = {"model": hashlib.sha256(b"reviewed").hexdigest()}
    destination = tmp_path / "restored"
    restore(source, destination, files)
    verify(destination, files)
    assert list(destination.iterdir()) == [destination / "model"]

    with pytest.raises(FileExistsError):
        restore(source, destination, files)
    assert (destination / "model").read_bytes() == b"reviewed"


def test_rejects_changed_bytes_and_symlinked_inputs(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    model = source / "model"
    model.write_bytes(b"changed")
    files = {"model": hashlib.sha256(b"reviewed").hexdigest()}
    destination = tmp_path / "restored"
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        restore(source, destination, files)
    assert not destination.exists()

    reviewed = tmp_path / "reviewed"
    reviewed.write_bytes(b"reviewed")
    model.unlink()
    model.symlink_to(reviewed)
    with pytest.raises(ValueError, match="symbolic link"):
        restore(source, destination, files)
    assert not destination.exists()
