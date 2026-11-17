"""Pydantic schemas for the medicine intelligence engine."""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.common import UTCDateTime


class MedicineAliasOut(BaseModel):
    alias: str
    kind: str


class MedicineSummary(BaseModel):
    id: int
    slug: str
    generic_name: str
    brand_names: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    forms: list[str] = Field(default_factory=list)
    verified: bool = False
    source_name: str = ""
    region: str = "IN"


class MedicineMatchOut(MedicineSummary):
    confidence: float
    match_type: str
    matched_text: str


class MedicineSearchResponse(BaseModel):
    query: str
    total: int
    results: list[MedicineMatchOut]
    disclaimer: str


class MedicineExternalOut(BaseModel):
    indications: str = ""
    warnings: str = ""
    adverse_reactions: str = ""
    related_names: list[str] = Field(default_factory=list)
    label_id: str = ""
    effective_time: str = ""


class MedicineVerificationOut(BaseModel):
    status: str
    message: str


class MedicineDetail(MedicineSummary):
    uses: str = ""
    precautions: str = ""
    side_effects: str = ""
    prescription_notes: str = ""
    aliases: list[MedicineAliasOut] = Field(default_factory=list)
    source_url: str = ""
    external_source: Optional[str] = None
    external_url: Optional[str] = None
    external_fetched_at: Optional[UTCDateTime] = None
    external: Optional[MedicineExternalOut] = None
    verification: Optional[MedicineVerificationOut] = None
    disclaimer: str


class MedicineScanCandidate(MedicineSummary):
    confidence: float
    matched_text: str
    detected_strength: str = ""


class MedicineScanResponse(BaseModel):
    ocr_text: str
    ocr_confidence: float
    candidates: list[MedicineScanCandidate]
    warning: Optional[str] = None
    disclaimer: str


class MedicineSourceRef(BaseModel):
    """A citation shown beside an AI explanation."""

    name: str
    url: str = ""
    kind: str  # curated | label


class MedicineExplanationOut(BaseModel):
    medicine_id: int
    generic_name: str
    language: str
    text: str
    model: str
    source: str
    sources: list[MedicineSourceRef] = Field(default_factory=list)
    disclaimer: str


class MedicineExplainResponse(BaseModel):
    medicine: MedicineSummary
    explanation: MedicineExplanationOut


MEDICINE_DISCLAIMER = (
    "Educational medicine information only. This is not a prescription, and it "
    "never recommends a dose. Brand names are matched from text and can be "
    "misread — confirm the medicine, strength and instructions on the actual "
    "packet or with a pharmacist before taking anything."
)
