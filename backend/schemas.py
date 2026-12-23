"""Public response shapes shown by the OpenAPI workspace."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

Probability = Annotated[float, Field(ge=0, le=1)]
Verdict = Literal["supported", "contradicted", "insufficient_evidence", "conflicting_evidence", "unable_to_verify"]


class DecisionThresholds(BaseModel):
    review: Probability
    high: Probability


class Risk(BaseModel):
    score: Probability | None
    level: Literal["unavailable", "low", "review", "high"]
    method: str
    uncertainty: str
    thresholds: DecisionThresholds | None = None


class Attribution(BaseModel):
    feature: str
    contribution: float


class BenchmarkConfidence(BaseModel):
    test_count: int
    ece: Probability
    brier: Probability


class Module(BaseModel):
    modality: str
    probability: Probability | None
    version: str | None
    model: str | None
    status: str
    explanation: list[Attribution]
    explanation_method: str | None = None
    explanation_baseline: float | None = None
    explanation_margin: float | None = None
    explanation_remainder: float | None = None
    benchmark_confidence: BenchmarkConfidence | None = None
    characteristics: dict[str, float] | None = None


class Indicator(BaseModel):
    label: str
    match: str
    source: str


class OcrRegion(BaseModel):
    text: str
    box: tuple[int, int, int, int]
    confidence: Probability
    suspicious: bool


class OcrResult(BaseModel):
    text: str
    confidence: Probability | None
    width: int
    height: int
    regions: list[OcrRegion]
    qr_count: int
    qr_urls: list[str] = Field(default_factory=list)


class Evidence(BaseModel):
    title: str
    url: str
    published_at: str | None
    excerpt: str
    relation: Literal["supported", "contradicted", "context"]
    similarity: Probability
    publisher: str | None = None


class Claim(BaseModel):
    text: str
    state: Verdict
    evidence: list[Evidence]


class FactResult(BaseModel):
    state: Verdict
    claims: list[Claim]


class AnalysisNotice(BaseModel):
    code: Literal["email_sms_fallback", "model_unavailable", "ocr_unavailable", "ocr_failed"]
    message: str


class Analysis(BaseModel):
    id: UUID
    kind: Literal["text", "email", "url", "screenshot", "claim"]
    created_at: datetime
    risk: Risk
    modules: list[Module]
    indicators: list[Indicator]
    precautions: list[str]
    limitations: list[str]
    notices: list[AnalysisNotice] = Field(default_factory=list)
    text_model_dataset: Literal["sms", "email"] | None = None
    ocr: OcrResult | None = None
    fact: FactResult | None = None
