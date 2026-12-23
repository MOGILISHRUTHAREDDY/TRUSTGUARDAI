"""Acquire official archives without contacting any domain contained in the data."""
import argparse
import csv
import hashlib
import io
import os
import re
import tarfile
from email import policy
from email.parser import BytesParser
from html.parser import HTMLParser
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from zipfile import ZipFile, is_zipfile

SOURCES = {
    "sms": "https://archive.ics.uci.edu/static/public/228/sms+spam+collection.zip",
    "urls": "https://archive.ics.uci.edu/static/public/967/phiusiil+phishing+url+dataset.zip",
}
SOURCE_SHA256 = {
    "sms": "1587ea43e58e82b14ff1f5425c88e17f8496bfcdb67a583dbff9eefaf9963ce3",
    "urls": "0a639fd03aea6308c5b1c10c92aa23c2ce1505447a9137271865cd0badc9a59a",
}


def acquire(kind: str, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{kind}.zip"
    if path.exists():
        if checksum(path) != SOURCE_SHA256[kind]:
            raise ValueError(f"{kind}: local archive differs from the benchmark. Preserve it separately before restoring.")
    else:
        with urlopen(SOURCES[kind], timeout=180) as response:
            archive = response.read(25_000_001)
        if len(archive) > 25_000_000:
            raise ValueError("Archive exceeds expected size.")
        with NamedTemporaryFile(dir=directory, prefix=f"{kind}-", suffix=".part", delete=False) as pending:
            staging = Path(pending.name)
            pending.write(archive)
        try:
            if not is_zipfile(staging) or checksum(staging) != SOURCE_SHA256[kind]:
                raise ValueError(f"{kind}: publisher archive differs from the pinned benchmark.")
            os.replace(staging, path)
        finally:
            staging.unlink(missing_ok=True)
    return path


def checksum(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


EMAIL_SOURCE = "https://spamassassin.apache.org/old/publiccorpus/"
EMAIL_ARCHIVES = {
    "easy_ham": "2b7b65904bcfcc31d2b5f51946f2d261370b257402cbbd62930b46ab83367438",
    "hard_ham": "ce2ce67880643dbde65ea7f85bffbfe4417349c4bd80b6b0de56262ae6b0a9c9",
    "spam": "c08debc32413804949a866be45ef78195cec2cbafd1da744ed76cdb860589743",
}


class VisibleHTML(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = None

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "head"}:
            self.hidden = tag

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None

    def handle_data(self, data):
        if self.hidden is None:
            self.parts.append(data)


def acquire_email(directory: Path) -> Path:
    directory = directory / "email"
    directory.mkdir(parents=True, exist_ok=True)
    for cohort, digest in EMAIL_ARCHIVES.items():
        name = f"20030228_{cohort}.tar.bz2"
        path = directory / name
        if not path.exists():
            with urlopen(EMAIL_SOURCE + name, timeout=60) as response:
                data = response.read(5_000_001)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Unexpected email archive checksum")
            with NamedTemporaryFile(dir=directory, suffix=".part", delete=False) as pending:
                staging = Path(pending.name)
                pending.write(data)
            try:
                os.replace(staging, path)
            finally:
                staging.unlink(missing_ok=True)
        if checksum(path) != digest:
            raise ValueError("Unexpected email archive checksum")
    return directory


def email_records(directory: Path):
    parser = BytesParser(policy=policy.default)
    for cohort in EMAIL_ARCHIVES:
        with tarfile.open(directory / f"20030228_{cohort}.tar.bz2", "r:bz2") as archive:
            for member in archive:
                if not (member.isfile() and member.size <= 500_000
                        and re.fullmatch(rf"(?:\./)?{cohort}/[0-9]+\.[a-f0-9]{{32}}", member.name)):
                    continue
                file = archive.extractfile(member)
                if file is None:
                    continue
                with file:
                    try:
                        message = parser.parsebytes(file.read())
                        body = message.get_body(preferencelist=("plain", "html"))
                        if body is None:
                            continue
                        payload = body.get_payload(decode=True)
                        if not isinstance(payload, bytes):
                            continue
                        content = payload.decode(body.get_content_charset() or "utf-8", "replace")
                        if body.get_content_type() == "text/html":
                            html = VisibleHTML()
                            html.feed(content)
                            content = " ".join(html.parts)
                        subject = str(message.get("Subject", ""))
                    except (LookupError, ValueError, AttributeError):
                        continue
                if content.strip():
                    yield f"{subject} {content}"[:10000], int(cohort == "spam")


def dataset_digest(kind, archive):
    if kind != "email":
        return checksum(archive)
    hashes = [checksum(archive / f"20030228_{cohort}.tar.bz2") for cohort in EMAIL_ARCHIVES]
    return hashlib.sha256("\n".join(hashes).encode()).hexdigest()


def records(kind: str, path: Path):
    if kind == "email":
        yield from email_records(path)
        return
    with ZipFile(path) as archive:
        if kind == "sms":
            with io.TextIOWrapper(archive.open("SMSSpamCollection"), encoding="utf-8", errors="replace") as rows:
                for record in rows:
                    label, separator, text = record.strip().partition("\t")
                    if separator and label in {"spam", "ham"} and text.strip():
                        yield text, int(label == "spam")
        else:
            with io.TextIOWrapper(archive.open("PhiUSIIL_Phishing_URL_Dataset.csv"), encoding="utf-8-sig") as rows:
                for row in csv.DictReader(rows):
                    if row["URL"] and row["label"] in {"0", "1"}:
                        yield row["URL"], int(row["label"] == "0")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", choices=[*SOURCES, "all"])
    parser.add_argument("--directory", type=Path, default=Path("data/raw"))
    args = parser.parse_args()
    kinds = SOURCES if args.dataset == "all" else [args.dataset]
    for kind in kinds:
        file = acquire(kind, args.directory)
        print(f"{file} sha256={checksum(file)}")


if __name__ == "__main__":
    main()
