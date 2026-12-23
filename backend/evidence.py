"""Retrieve local evidence and compare only explicitly reviewed propositions."""

from __future__ import annotations

import json
import logging
import os
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from itertools import islice
from math import log, sqrt
from pathlib import Path
from typing import Literal, TypedDict
from urllib.parse import urlsplit

Verdict = Literal["supported", "contradicted", "conflicting_evidence", "insufficient_evidence", "unable_to_verify"]
Relation = Literal["supported", "contradicted", "context"]
MAX_CLAIMS = 8
MAX_SENTENCE_CHARS = 500
LOGGER = logging.getLogger(__name__)
TERMS = re.compile(r"[^\W_]+", re.UNICODE)
COMMON_WORDS = frozenset(
    "a an the of for are is and or in to at by with can do does not has was were on from it".split()
)


class Evidence(TypedDict):
    title: str
    url: str
    published_at: str | None
    excerpt: str
    relation: Relation
    similarity: float
    publisher: str


class ClaimResult(TypedDict):
    text: str
    state: Verdict
    evidence: list[Evidence]


class Verification(TypedDict):
    state: Verdict
    claims: list[ClaimResult]
    limitations: list[str]


@dataclass(frozen=True)
class Source:
    title: str
    url: str
    published_at: str | None
    excerpt: str
    topic: str
    supported_patterns: tuple[str, ...]
    contradicted_patterns: tuple[str, ...]


@lru_cache(maxsize=1)
def _load_sources() -> tuple[Source, ...]:
    records = json.loads(Path(__file__).with_name("evidence_data.json").read_text(encoding="utf-8"))
    for record in records:
        url = urlsplit(record["url"])
        if url.scheme != "https" or not url.hostname or url.username is not None or url.password is not None:
            raise ValueError("Evidence source must have a credential-free HTTPS citation.")
    return tuple(
        Source(
            title=record["title"],
            url=record["url"],
            published_at=record["published_at"],
            excerpt=record["excerpt"],
            topic=record["topic"],
            supported_patterns=tuple(record["supported_patterns"]),
            contradicted_patterns=tuple(record["contradicted_patterns"]),
        )
        for record in records
    )


def _term_counts(text: str) -> Counter[str]:
    text = unicodedata.normalize("NFKC", text).casefold()
    return Counter(word for word in TERMS.findall(text) if word not in COMMON_WORDS)


@lru_cache(maxsize=4)
def _lexical_index(sources: tuple[Source, ...]) -> tuple[dict[str, float], tuple[dict[str, float], ...]]:
    documents = [_term_counts(f"{source.topic} {source.excerpt}") for source in sources]
    frequency = Counter(word for document in documents for word in document)
    weights = {word: 1 + log((1 + len(documents)) / (1 + count)) for word, count in frequency.items()}
    return weights, tuple(_unit_vector(document, weights) for document in documents)


def _unit_vector(counts: Counter[str], weights: dict[str, float]) -> dict[str, float]:
    vector = {
        word: (1 + log(count)) * weights[word]
        for word, count in counts.items()
        if word in weights
    }
    norm = sqrt(sum(value * value for value in vector.values())) or 1.0
    return {word: value / norm for word, value in vector.items()}


@lru_cache(maxsize=2)
def _semantic_index(directory: str, sources: tuple[Source, ...]):
    # The application operator configures this directory. Only local vetted
    # model files are used, and a failed optional model falls back to TF-IDF.
    path = Path(directory).expanduser()
    if not path.is_dir():
        return None
    try:
        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(
            str(path.resolve()),
            local_files_only=True,
            trust_remote_code=False,
            device="cpu",
            model_kwargs={"use_safetensors": True},
        )
        vectors = model.encode(
            [f"{source.topic}. {source.excerpt}" for source in sources],
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return model, vectors
    except (ImportError, OSError, RuntimeError, ValueError):
        LOGGER.warning("Local evidence embedding model could not be loaded")
        return None


def _similarities(
    claim: str,
    sources: tuple[Source, ...],
    semantic: tuple | None,
) -> list[float]:
    weights, vectors = _lexical_index(sources)
    counts = _term_counts(claim)
    query = _unit_vector(counts, weights)
    # We discount short keyword coincidences when projecting an out-of-domain claim.
    vocabulary_coverage = len(query) / max(1, len(counts))
    lexical = [sum(value * query.get(word, 0) for word, value in vector.items()) * vocabulary_coverage
               for vector in vectors]
    if semantic is None:
        return lexical
    model, embeddings = semantic
    embedding = model.encode([claim], normalize_embeddings=True, show_progress_bar=False)[0]
    return [0.3 * keyword + 0.7 * max(0.0, float(dense))
            for keyword, dense in zip(lexical, embeddings @ embedding, strict=True)]


def _compare(claim: str, source: Source) -> Relation:
    normalized = unicodedata.normalize("NFKC", claim).casefold().replace("’", "'")
    normalized = " ".join(normalized.split()).rstrip(".!")
    if any(re.fullmatch(pattern, normalized) for pattern in source.supported_patterns):
        return "supported"
    if any(re.fullmatch(pattern, normalized) for pattern in source.contradicted_patterns):
        return "contradicted"
    return "context"


def _claim_result(claim: str, sources: tuple[Source, ...], semantic: tuple | None) -> ClaimResult:
    if len(claim) > MAX_SENTENCE_CHARS or claim.endswith("?"):
        return {"text": claim, "state": "unable_to_verify", "evidence": []}
    letters = [letter for letter in claim if letter.isalpha()]
    if not letters or sum(letter.isascii() for letter in letters) / len(letters) < 0.75:
        return {"text": claim, "state": "unable_to_verify", "evidence": []}

    evidence: list[Evidence] = []
    cutoff = 0.34 if semantic is not None else 0.18
    for source, similarity in zip(sources, _similarities(claim, sources, semantic), strict=True):
        relation = _compare(claim, source)
        if relation == "context" and similarity < cutoff:
            continue
        evidence.append(
            {
                "title": source.title,
                "url": source.url,
                "published_at": source.published_at,
                "excerpt": source.excerpt,
                "relation": relation,
                "similarity": round(max(0.0, min(1.0, similarity)), 4),
                "publisher": urlsplit(source.url).hostname or "",
            }
        )
    evidence.sort(key=lambda item: (item["relation"] != "context", item["similarity"]), reverse=True)
    relations = {item["relation"] for item in evidence}
    state: Verdict = "insufficient_evidence"
    if {"supported", "contradicted"} <= relations:
        state = "conflicting_evidence"
    elif "contradicted" in relations:
        state = "contradicted"
    elif "supported" in relations:
        state = "supported"
    return {"text": claim, "state": state, "evidence": evidence}


def verify_claim(text: str) -> Verification:
    """Review candidate English statements against a small, offline source set."""
    limitations = [
        "Coverage is limited to a small, curated collection of public sources. Live web search is disabled.",
        "A verdict requires an English statement matching a reviewed proposition. Similarity ranks context only.",
    ]
    try:
        sources = _load_sources()
    except (OSError, ValueError, KeyError, TypeError):
        LOGGER.error("Local evidence index is unavailable")
        sources = ()
    if not sources:
        limitations.append("The evidence index is unavailable.")
        return {"state": "unable_to_verify", "claims": [], "limitations": limitations}

    configured_directory = os.environ.get("TRUTHLENS_EMBEDDING_DIR")
    semantic = _semantic_index(configured_directory, sources) if configured_directory else None
    if configured_directory and semantic is None:
        limitations.append("The local embedding model is unavailable. Retrieval used TF-IDF matching.")
    elif semantic is None:
        limitations.append("Retrieval used TF-IDF matching.")
    else:
        limitations.append("Context ranking blended lexical TF-IDF with local semantic similarity.")

    candidates = re.split(r"(?<=[.!?])\s+|[\r\n]+", text.strip())
    sentences = list(islice(dict.fromkeys(candidate.strip() for candidate in candidates if candidate.strip()), MAX_CLAIMS + 1))
    if len(sentences) > MAX_CLAIMS:
        limitations.append(f"Only the first {MAX_CLAIMS} distinct sentences were reviewed.")
    try:
        claims = [_claim_result(claim, sources, semantic) for claim in sentences[:MAX_CLAIMS]]
    except (OSError, RuntimeError, ValueError):
        if semantic is None:
            raise
        LOGGER.warning("Local evidence embedding inference failed")
        limitations.append("The local embedding model could not complete retrieval. Retrieval used TF-IDF matching.")
        claims = [_claim_result(claim, sources, None) for claim in sentences[:MAX_CLAIMS]]
    states = {claim["state"] for claim in claims}
    state: Verdict = "insufficient_evidence"
    if "conflicting_evidence" in states:
        state = "conflicting_evidence"
    elif len(states) == 1:
        state = next(iter(states))
    elif not states:
        state = "unable_to_verify"
    else:
        limitations.append("Review each sentence separately for its evidence state.")
    return {"state": state, "claims": claims, "limitations": limitations}
