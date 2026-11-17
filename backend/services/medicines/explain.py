"""Catalogue-grounded AI explanations for medicines.

The model only sees the stored reference row (uses, precautions, side effects,
prescription-reading notes and the source). It never receives a dosing field,
because none exists, and the prompt forbids producing one. When the provider is
unavailable the same content is rendered from a deterministic template.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from app.models import Medicine
from services.ai import prompts
from services.ai.llm_provider import LLMProvider

logger = logging.getLogger(__name__)

LANGUAGES = ("en", "hi", "hinglish")

HEADINGS = {
    "en": {
        "uses": "What is this medicine used for?",
        "prescription": "How to read your prescription",
        "watch": "What to watch out for",
        "questions": "Questions for your doctor or pharmacist",
        "source": "Source",
        "curated": "curated summary, not yet confirmed against a drug label",
        "verified": "verified against the linked drug label",
        "stored_english": "",
    },
    "hi": {
        "uses": "यह दवा किस काम आती है?",
        "prescription": "अपना पर्चा कैसे पढ़ें",
        "watch": "किन बातों का ध्यान रखें",
        "questions": "डॉक्टर या फार्मासिस्ट से क्या पूछें",
        "source": "स्रोत",
        "curated": "संकलित सारांश, अभी किसी दवा लेबल से पुष्टि नहीं हुई",
        "verified": "जुड़े हुए दवा लेबल से पुष्टि की गई",
        "stored_english": "नोट: संदर्भ सारांश अंग्रेज़ी में संग्रहित है।",
    },
    "hinglish": {
        "uses": "Yeh dawa kis kaam aati hai?",
        "prescription": "Apna prescription kaise padhein",
        "watch": "Kya dhyan rakhna chahiye",
        "questions": "Doctor ya pharmacist se kya poochein",
        "source": "Source",
        "curated": "curated summary, abhi kisi drug label se confirm nahi hui",
        "verified": "linked drug label se verify ki gayi",
        "stored_english": "Note: reference summary English mein stored hai.",
    },
}

QUESTIONS = {
    "en": (
        "Why was this medicine prescribed for me?",
        "Which side effects should make me contact you?",
        "Does it interact with anything else I take?",
    ),
    "hi": (
        "यह दवा मुझे क्यों लिखी गई है?",
        "किन दुष्प्रभावों पर मुझे आपसे संपर्क करना चाहिए?",
        "क्या यह मेरी अन्य दवाओं से क्रिया करती है?",
    ),
    "hinglish": (
        "Yeh dawa mujhe kyun likhi gayi hai?",
        "Kis side effect par mujhe aapse contact karna chahiye?",
        "Kya yeh meri doosri dawaon se interact karti hai?",
    ),
}


@dataclass
class MedicineExplanation:
    text: str
    model: str
    source: str


def _brand_names(medicine: Medicine) -> list[str]:
    return [alias.alias for alias in medicine.aliases if alias.kind == "brand"]


def _payload(medicine: Medicine) -> dict:
    return {
        "generic_name": medicine.generic_name,
        "brand_names": _brand_names(medicine),
        "strengths": list(medicine.strengths or []),
        "forms": list(medicine.forms or []),
        "uses": medicine.uses,
        "precautions": medicine.precautions,
        "side_effects": medicine.side_effects,
        "prescription_instructions_as_printed": medicine.prescription_notes,
        "source": {
            "name": medicine.source_name,
            "url": medicine.source_url,
            "label_url": medicine.external_url or "",
        },
        "verified": medicine.verified,
        "region": medicine.region,
    }


def render_template(medicine: Medicine, language: str) -> str:
    language = language if language in LANGUAGES else "en"
    labels = HEADINGS[language]
    questions = "\n".join(f"- {question}" for question in QUESTIONS[language])
    status = labels["verified"] if medicine.verified else labels["curated"]
    source = medicine.source_name or "MediExplain curated summary"
    note = f"{labels['stored_english']}\n\n" if labels["stored_english"] else ""

    return (
        f"{note}"
        f"**{labels['uses']}**\n{medicine.uses}\n\n"
        f"**{labels['prescription']}**\n{medicine.prescription_notes}\n\n"
        f"**{labels['watch']}**\n{medicine.precautions} {medicine.side_effects}\n\n"
        f"**{labels['questions']}**\n{questions}\n\n"
        f"**{labels['source']}**\n{source} — {status}."
    )


def explain_medicine(
    medicine: Medicine, language: str, provider: LLMProvider | None
) -> MedicineExplanation:
    """Ask the model for an explanation, falling back to the template."""
    language = language if language in LANGUAGES else "en"

    if provider is not None:
        try:
            text = provider.generate(
                prompts.MEDICINE_SYSTEM_PROMPT,
                prompts.build_medicine_prompt(_payload(medicine), language),
            )
            if len(text.strip()) >= 20:
                return MedicineExplanation(
                    text=text.strip(),
                    model=provider.model or "unknown",
                    source=provider.name,
                )
            logger.warning("LLM returned an unusably short medicine explanation.")
        except Exception as exc:  # noqa: BLE001 - degrade to the template
            logger.warning(
                "AI provider unavailable for medicine explanation (%s); using template.",
                type(exc).__name__,
            )

    return MedicineExplanation(
        text=render_template(medicine, language),
        model="template",
        source="template",
    )
