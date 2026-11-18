"""Retrieval-augmented answer generation with a safe deterministic fallback.

The model only sees chunks that were retrieved from the selected source. If the
provider is unavailable, the answer is assembled from the same chunks, so the
chat still returns citable evidence without inventing anything.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional, Sequence

from services.ai import prompts
from services.ai.llm_provider import LLMProvider
from services.rag_service import RetrievedChunk

logger = logging.getLogger(__name__)

RAG_LANGUAGES = ("en", "hi", "hinglish")

# Dosing questions are refused. Broad words such as "medicine" are allowed,
# because explaining a medicine is the point of the medicine knowledge base.
_DOSING_PATTERNS = (
    re.compile(r"\b(dose|dosage|dosing)\b", re.IGNORECASE),
    re.compile(
        r"\b(how much|how many)\b.{0,40}\b(take|taking|tablet|capsule|mg|mcg|ml|dose|times?|daily|frequency)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(should|can|may)\s+i\s+(take|use|start|stop)\b", re.IGNORECASE),
    re.compile(r"\b(prescribe|prescription)\b.{0,30}\b(me|for me)\b", re.IGNORECASE),
    re.compile(r"\b(which|what)\s+(medicine|drug|tablet)\s+(should|do)\s+i\b", re.IGNORECASE),
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:mg|mcg|ml|iu)\b", re.IGNORECASE),
    re.compile(r"\b(kitni|kitna|kitne)\b.{0,30}\b(dose|dawa|goli|tablet|baar|matra)\b", re.IGNORECASE),
    re.compile(r"\b(mujhe|meri|mera)\b.{0,30}\b(ilaaj|dawa|dawai|dose)\b", re.IGNORECASE),
)

_DIAGNOSIS_PATTERNS = (
    re.compile(
        r"\b(do i have|diagnose me|diagnosis|am i (diabetic|anemic|anaemic|pregnant)|"
        r"is it (cancer|diabetes|anemia|anaemia|thyroid))\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bkya mujhe\b.{0,40}\b(bimari|diabetes|anemia|thyroid)\b", re.IGNORECASE),
)

_TREATMENT_PATTERNS = (
    re.compile(
        r"\b(recommend|suggest)\b.{0,30}\b(medicine|drug|treatment|therapy)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bwhat\s+(medicine|drug)\s+(should|can)\s+i\b", re.IGNORECASE),
    re.compile(r"\b(ilaaj|treatment)\b.{0,20}\b(kya|batao|bataiye)\b", re.IGNORECASE),
)


@dataclass
class RagAnswer:
    text: str
    model: str
    source: str


def is_unsafe_question(question: str) -> bool:
    return any(
        pattern.search(question)
        for pattern in (*_DOSING_PATTERNS, *_DIAGNOSIS_PATTERNS, *_TREATMENT_PATTERNS)
    )


def refusal(language: str) -> RagAnswer:
    language = language if language in RAG_LANGUAGES else "en"
    if language == "hi":
        text = (
            "मैं किसी बीमारी का निदान नहीं कर सकता और न ही दवा, खुराक या इलाज बता सकता हूँ। "
            "खुराक और इलाज का निर्णय केवल योग्य चिकित्सक या फार्मासिस्ट कर सकते हैं। "
            "मैं रिपोर्ट के मानों और संदर्भ सीमाओं को समझा सकता हूँ, और दवा की संदर्भ जानकारी "
            "बता सकता हूँ। कृपया अपने डॉक्टर से सलाह लें।"
        )
    elif language == "hinglish":
        text = (
            "Main kisi bimari ka diagnosis nahi kar sakta aur na hi medicine, dose ya treatment "
            "bata sakta hoon. Dose aur treatment ka decision sirf qualified doctor ya pharmacist "
            "kar sakte hain. Main report ki values aur reference ranges samjha sakta hoon, aur "
            "medicine ki reference information bata sakta hoon. Kripya apne doctor se salah lein."
        )
    else:
        text = (
            "I can't diagnose a condition or recommend a medicine, dose or treatment. Dosing and "
            "treatment decisions need a qualified clinician or pharmacist who can examine you and "
            "review your history. I can explain the values and reference ranges in your report, "
            "and summarise the stored reference information for a medicine. Please speak to your "
            "doctor for advice."
        )
    return RagAnswer(text=text, model="template", source="template")


def _language(language: str) -> str:
    return language if language in RAG_LANGUAGES else "en"


def _source_payload(chunk: RetrievedChunk) -> dict:
    payload = chunk.payload or {}
    if chunk.kind == "medicine":
        source = payload.get("source_name") or "MediExplain curated summary"
        url = payload.get("external_url") or payload.get("source_url") or ""
    else:
        source = payload.get("filename") or "Uploaded report"
        url = ""
    return {
        "ref": chunk.ref,
        "kind": chunk.kind,
        "title": chunk.title,
        "page": chunk.page,
        "text": chunk.text,
        "source": source,
        "url": url,
        "verified": payload.get("verified"),
    }


def source_payloads(chunks: Sequence[RetrievedChunk]) -> list[dict]:
    return [_source_payload(chunk) for chunk in chunks]


def _fallback_text(chunks: Sequence[RetrievedChunk], language: str) -> str:
    language = _language(language)
    if not chunks:
        if language == "hi":
            return (
                "**कोई मिलता-जुलता संदर्भ नहीं मिला**\n"
                "चुने गए स्रोत में इस प्रश्न से संबंधित जानकारी नहीं मिली। कृपया किसी जाँच, "
                "दवा या लक्षण का नाम स्पष्ट रूप से लिखकर फिर पूछें।"
            )
        if language == "hinglish":
            return (
                "**Koi matching reference nahi mila**\n"
                "Chune gaye source mein is question se related information nahi mili. Kripya test, "
                "medicine ya symptom ka naam likh kar dobara poochhein."
            )
        return (
            "**No matching reference found**\n"
            "I could not retrieve information about this question from the selected source. Try "
            "naming a specific test, result, medicine or side effect."
        )

    lines: list[str] = []
    for chunk in chunks:
        payload = chunk.payload or {}
        if chunk.kind == "medicine":
            section = str(payload.get("section", "reference")).replace("_", " ")
            label = f"{chunk.title} — {section} ({chunk.ref})"
        else:
            page = f", page {chunk.page}" if chunk.page else ""
            label = f"{chunk.title}{page} ({chunk.ref})"
        snippet = " ".join(chunk.text.split())
        if len(snippet) > 420:
            snippet = snippet[:417].rstrip() + "…"
        lines.append(f"- **{label}**: {snippet}")

    if language == "hi":
        header = "**प्राप्त संदर्भ**"
        note = (
            "यह उत्तर केवल ऊपर दिए गए संदर्भों से बनाया गया है। यह निदान या दवा की सलाह नहीं है; "
            "कृपया अपने डॉक्टर या फार्मासिस्ट से चर्चा करें।"
        )
    elif language == "hinglish":
        header = "**Retrieved references**"
        note = (
            "Yeh answer sirf upar diye gaye references se banaya gaya hai. Yeh diagnosis ya "
            "medicine advice nahi hai; kripya apne doctor ya pharmacist se baat karein."
        )
    else:
        header = "**Retrieved references**"
        note = (
            "This answer is built only from the references above. It is not a diagnosis or "
            "medicine advice; please discuss it with your doctor or pharmacist."
        )
    return "\n".join([header, "", *lines, "", note])


def fallback_answer(chunks: Sequence[RetrievedChunk], language: str) -> RagAnswer:
    return RagAnswer(
        text=_fallback_text(chunks, language),
        model="template",
        source="template",
    )


def generate_answer(
    question: str,
    chunks: Sequence[RetrievedChunk],
    language: str,
    provider: Optional[LLMProvider] = None,
    history: Sequence[tuple[str, str]] = (),
) -> RagAnswer:
    language = _language(language)
    if not chunks:
        return fallback_answer(chunks, language)

    if provider is not None:
        try:
            transcript = "\n".join(
                f"{'User' if role == 'user' else 'Assistant'}: {content[:600]}"
                for role, content in list(history)[-6:]
            )
            text = provider.generate(
                prompts.RAG_SYSTEM_PROMPT,
                prompts.build_rag_prompt(
                    question=question,
                    sources=source_payloads(chunks),
                    language=language,
                    history=transcript,
                ),
            )
            if len(text.strip()) >= 20:
                return RagAnswer(
                    text=text.strip(),
                    model=provider.model or "unknown",
                    source=provider.name,
                )
            logger.warning("LLM returned an unusably short RAG answer; using evidence.")
        except Exception as exc:  # noqa: BLE001 - degrade to retrieved evidence
            logger.warning(
                "AI provider unavailable for RAG chat (%s); using retrieved evidence.",
                type(exc).__name__,
            )

    return fallback_answer(chunks, language)
