"""Fast <5ms regex document and platform router for raw OCR text."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

Platform = Literal["doordash", "ubereats", "roadie", "unknown"]
DocType = Literal["OFFER_CARD", "EARNINGS_SUMMARY", "RECEIPT"]

_DOORDASH_RE = re.compile(
    r"\b(doordash|dasher|dash\s*now|guaranteed|incl\.\s*tips|total\s*may\s*be\s*higher|accept\s*by|decline|customer\s*dropoff|all\s*orders\s*are\s*picked\s*up\s*at\s*the\s*same\s*facility|deliver\s*by)\b",
    re.IGNORECASE,
)
_UBEREATS_RE = re.compile(
    r"\b(uber\s*eats|ubereats|includes\s*expected\s*tip|delivery\s*\(\d+\s*min\)|match|radar)\b",
    re.IGNORECASE,
)
_ROADIE_RE = re.compile(
    r"\b(roadie|roadie\s*xd|cross[- ]?dock|submit\s*offer|gig\s*details|stops?\s*\(\d+\)|\d+\s*stops?|home\s*depot|tractor\s*supply|best\s*buy)\b",
    re.IGNORECASE,
)

_EARNINGS_RE = re.compile(
    r"\b(this\s*week|dash\s*time|active\s*time|weekly\s*earnings|total\s*earnings|payout\s*history|earnings\s*breakdown|balance)\b",
    re.IGNORECASE,
)
_RECEIPT_RE = re.compile(
    r"\b(receipt|subtotal|sales\s*tax|order\s*#\d+|gallons|unleaded|regular\s*gas|thank\s*you\s*for\s*your\s*purchase)\b",
    re.IGNORECASE,
)
_OFFER_HINT_RE = re.compile(
    r"(\$\s*\d+(?:\.\d{1,2})?|\b\d+(?:\.\d+)?\s*(?:mi|miles)\b|\baccept\b|\bsubmit\s*offer\b|\bdecline\b)",
    re.IGNORECASE,
)

_PAYOUT_RE = re.compile(r"\$\s*(\d+(?:\.\d{1,2})?)")
_MILES_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:mi|miles)\b", re.IGNORECASE)
_STOPS_RE = re.compile(r"\b(\d+)\s*(?:stops?|orders?|deliveries|drop[- ]?offs?)\b", re.IGNORECASE)
_DURATION_MIN_RE = re.compile(r"\b(\d+)\s*(?:min|mins|minutes)\b", re.IGNORECASE)
_DURATION_HR_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(?:hr|hrs|hour|hours)\b", re.IGNORECASE)


@dataclass(frozen=True)
class ParsedOCR:
    platform: Platform
    doc_type: DocType
    payout_usd: float | None
    miles: float | None
    stops: int
    est_minutes: int | None
    is_roadie_xd: bool


def route_ocr(raw_ocr_text: str, platform_hint: str | None = None) -> ParsedOCR:
    """Classify OCR text by platform and document type in <5ms."""
    text = raw_ocr_text or ""

    platform: Platform = "unknown"
    if platform_hint in ("doordash", "ubereats", "roadie"):
        platform = platform_hint  # type: ignore[assignment]
    elif _ROADIE_RE.search(text):
        platform = "roadie"
    elif _DOORDASH_RE.search(text):
        platform = "doordash"
    elif _UBEREATS_RE.search(text):
        platform = "ubereats"

    is_roadie_xd = bool(re.search(r"\b(roadie\s*xd|cross[- ]?dock)\b", text, re.IGNORECASE))

    if _EARNINGS_RE.search(text) and not re.search(r"\b(accept|submit\s*offer|decline)\b", text, re.IGNORECASE):
        doc_type: DocType = "EARNINGS_SUMMARY"
    elif _RECEIPT_RE.search(text):
        doc_type = "RECEIPT"
    elif _OFFER_HINT_RE.search(text):
        doc_type = "OFFER_CARD"
    else:
        doc_type = "OFFER_CARD"

    payout_match = _PAYOUT_RE.search(text)
    payout_usd = float(payout_match.group(1)) if payout_match else None

    miles_match = _MILES_RE.search(text)
    miles = float(miles_match.group(1)) if miles_match else None

    stops_match = _STOPS_RE.search(text)
    stops = int(stops_match.group(1)) if stops_match else (2 if is_roadie_xd else 1)

    est_minutes: int | None = None
    hr_match = _DURATION_HR_RE.search(text)
    min_match = _DURATION_MIN_RE.search(text)
    if hr_match:
        est_minutes = int(round(float(hr_match.group(1)) * 60))
        if min_match:
            est_minutes += int(min_match.group(1))
    elif min_match:
        est_minutes = int(min_match.group(1))

    return ParsedOCR(
        platform=platform,
        doc_type=doc_type,
        payout_usd=payout_usd,
        miles=miles,
        stops=stops,
        est_minutes=est_minutes,
        is_roadie_xd=is_roadie_xd,
    )
