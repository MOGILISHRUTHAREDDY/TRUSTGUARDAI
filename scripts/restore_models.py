"""Verify or privately restore the existing reviewed serving artifacts."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

LOCK = Path(__file__).resolve().parent.parent / "artifacts.lock.json"


def verify(root: Path, files: dict[str, str]) -> None:
    root = root.resolve(strict=True)
    for relative, digest in files.items():
        path = root / relative
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Missing file or symbolic link: {relative}")
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                raise ValueError(f"SHA-256 mismatch: {relative}")


def restore(source: Path, destination: Path, files: dict[str, str]) -> None:
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Choose a new destination: {destination}")
    verify(source, files)
    with TemporaryDirectory(prefix=".model-restore-", dir=destination.parent) as temporary:
        staged = Path(temporary) / "artifacts"
        for relative in files:
            target = staged / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / relative, target)
        verify(staged, files)
        # Reserve the name so concurrent restoration cannot overwrite an existing bundle.
        destination.mkdir()
        try:
            staged.rename(destination)
        except OSError:
            destination.rmdir()
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Existing reviewed artifact directory")
    parser.add_argument("--restore-to", type=Path, help="Copy verified files into a new directory")
    args = parser.parse_args()
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    files = lock["files"]
    if lock["format"] != 1 or not files:
        parser.error("Invalid artifact lock format.")
    try:
        if args.restore_to is None:
            verify(args.source, files)
        else:
            restore(args.source, args.restore_to, files)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Verified {len(files)} locked files at {args.restore_to or args.source}.")


if __name__ == "__main__":
    main()
