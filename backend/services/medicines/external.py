"""Optional external verification of medicine information.

Two free, key-less public sources are used:

* **openFDA drug labels** - the authoritative label text for uses, warnings and
  adverse reactions, with a link back to the label.
* **RxNorm** - additional brand/product names for the same ingredient.

Network access is optional. If it is unavailable the local curated summary is
still returned and the caller reports a clear "unavailable" status instead of
failing the request. Dosage sections are never imported: the engine does not
provide dosing advice.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

from app.config import settings
from app.models import Medicine

logger = logging.getLogger(__name__)

FIELD_LIMIT = 900

STATUS_VERIFIED = "verified"
STATUS_CACHED = "cached"
STATUS_UNAVAILABLE = "unavailable"


@dataclass
class Verification:
    status: str
    message: str
    source_name: str = ""
    source_url: str = ""
    summary: dict[str, Any] = field(default_factory=dict)


def _clean(text: Any, limit: int = FIELD_LIMIT) -> str:
    if isinstance(text, list):
        text = " ".join(str(part) for part in text if isinstance(part, str))
    if not isinstance(text, str):
        return ""
    collapsed = re.sub(r"\s+", " ", text).strip()
    if len(collapsed) > limit:
        collapsed = collapsed[:limit].rstrip() + "…"
    return collapsed


def _ingredient_name(medicine: Medicine) -> str:
    name = medicine.generic_name.split("(")[0]
    return name.strip()


def _fetch_openfda(name: str) -> Optional[dict[str, Any]]:
    search = f'openfda.generic_name:"{name}"'
    params: dict[str, Any] = {"search": search, "limit": 1}
    if settings.openfda_api_key:
        params["api_key"] = settings.openfda_api_key

    try:
        with httpx.Client(timeout=settings.medicine_lookup_timeout_seconds) as client:
            response = client.get(settings.openfda_base_url, params=params)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.info("openFDA lookup failed for %s: %s", name, exc)
        return None

    results = payload.get("results") or []
    if not results or not isinstance(results[0], dict):
        return None
    return results[0]


def _fetch_rxnorm_names(name: str) -> list[str]:
    try:
        with httpx.Client(timeout=settings.medicine_lookup_timeout_seconds) as client:
            response = client.get(settings.rxnorm_base_url, params={"name": name})
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.info("RxNorm lookup failed for %s: %s", name, exc)
        return []

    names: list[str] = []
    groups = (payload.get("drugGroup") or {}).get("conceptGroup") or []
    for group in groups:
        for concept in group.get("conceptProperties") or []:
            value = concept.get("name")
            if isinstance(value, str):
                names.append(value)
    return names


def _label_url(entry: dict[str, Any], name: str) -> str:
    openfda = entry.get("openfda") or {}
    spl_ids = openfda.get("spl_id") or []
    if spl_ids and isinstance(spl_ids[0], str):
        return (
            "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid="
            f"{spl_ids[0]}"
        )
    return f'{settings.openfda_base_url}?search=openfda.generic_name:"{name}"'


def verify_medicine(medicine: Medicine) -> Verification:
    """Look the medicine up externally. Never raises for network failures."""
    ingredient = _ingredient_name(medicine)
    entry = _fetch_openfda(ingredient)
    if entry is None:
        return Verification(
            status=STATUS_UNAVAILABLE,
            message=(
                "No external drug label could be retrieved right now. The curated "
                "summary is shown without a live verification."
            ),
        )

    openfda = entry.get("openfda") or {}
    related: list[str] = []
    for value in openfda.get("brand_name") or []:
        if isinstance(value, str):
            related.append(value)
    related.extend(_fetch_rxnorm_names(ingredient))

    deduped: list[str] = []
    seen: set[str] = set()
    for name in related:
        cleaned = name.strip()
        key = cleaned.lower()
        if not cleaned or key in seen or key == ingredient.lower():
            continue
        if len(cleaned) > 60:
            continue
        seen.add(key)
        deduped.append(cleaned)

    summary = {
        "indications": _clean(entry.get("indications_and_usage")),
        "warnings": _clean(entry.get("warnings") or entry.get("boxed_warning")),
        "adverse_reactions": _clean(entry.get("adverse_reactions")),
        "related_names": deduped[:12],
        "label_id": (openfda.get("id") or [""])[0] if openfda.get("id") else "",
        "effective_time": _clean(entry.get("effective_time"), 40),
    }
    if not any(
        summary[field] for field in ("indications", "warnings", "adverse_reactions")
    ):
        return Verification(
            status=STATUS_UNAVAILABLE,
            message="An external label was found but contained no usable summary text.",
        )

    return Verification(
        status=STATUS_VERIFIED,
        message="Verified against the openFDA drug label and RxNorm.",
        source_name="openFDA drug label",
        source_url=_label_url(entry, ingredient),
        summary=summary,
    )
