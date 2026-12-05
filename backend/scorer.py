"""Offer scoring via deterministic math + gemini-3.5-flash-lite (thinking: minimal)."""

from __future__ import annotations

import json
import math
import os
from datetime import datetime
from typing import Any

from google import genai
from google.genai import types

from .router import ParsedOCR

HOME_LAT = 40.315
HOME_LNG = -74.246
NB_XD_LAT = 40.486
NB_XD_LNG = -74.451

DOORDASH_HOTSPOTS = [
    ("Route 9 Marlboro Plaza", 40.335, -74.293),
    ("Route 9 Manalapan", 40.289, -74.316),
    ("Route 18 East Brunswick", 40.428, -74.384),
    ("Route 9 and 33 Freehold", 40.251, -74.294),
]


def nearest_doordash_hotspot(lat: float | None, lng: float | None) -> tuple[str, float]:
    ref_lat = lat if lat is not None else HOME_LAT
    ref_lng = lng if lng is not None else HOME_LNG
    best_name, best_dist = DOORDASH_HOTSPOTS[0][0], 999.0
    for name, hlat, hlng in DOORDASH_HOTSPOTS:
        d = haversine_miles(ref_lat, ref_lng, hlat, hlng)
        if d < best_dist:
            best_name, best_dist = name, d
    return best_name, best_dist


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 3958.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a)), 2)


def _homeward_bonus_active(shift_end_iso: str | None, captured_at_iso: str | None) -> bool:
    if not shift_end_iso:
        return False
    try:
        end_dt = datetime.fromisoformat(shift_end_iso)
        now_dt = datetime.fromisoformat(captured_at_iso) if captured_at_iso else datetime.now(end_dt.tzinfo)
        diff_min = (end_dt - now_dt).total_seconds() / 60.0
        return 0 <= diff_min <= 45
    except ValueError:
        return False


def _deterministic_score(
    parsed: ParsedOCR,
    wait_min: float,
    traffic_mult: float,
    vehicle_cpm_usd: float,
    deadhead_miles: float,
    homeward_bonus: bool,
) -> dict[str, Any]:
    if parsed.doc_type != "OFFER_CARD":
        return {
            "verdict": "LOGGED",
            "confidence": 0.95,
            "est_hourly_usd": 0.0,
            "est_dollars_per_mile": 0.0,
            "spoken_reason": f"Logged {parsed.doc_type.lower().replace('_', ' ')}.",
        }

    payout = parsed.payout_usd or 0.0
    miles = parsed.miles or 1.0
    net_payout = max(0.0, payout - (miles * vehicle_cpm_usd))

    if parsed.est_minutes and parsed.est_minutes > 0:
        total_min = parsed.est_minutes * traffic_mult + (wait_min * 0.5)
    else:
        drive_min = (miles / 25.0) * 60.0 * traffic_mult
        extra_stop_min = max(0, parsed.stops - 1) * 4.5
        total_min = max(12.0, drive_min + wait_min + extra_stop_min)

    est_hourly = round((net_payout / total_min) * 60.0, 2) if total_min > 0 else 0.0
    est_dpm = round(net_payout / max(miles, 0.5), 2)

    if parsed.platform == "roadie":
        if parsed.is_roadie_xd:
            take = est_hourly >= 30.0
        else:
            take = est_hourly >= 28.0 and est_dpm >= 1.25
    else:
        floor_hr = 22.0 if homeward_bonus else 25.0
        floor_dpm = 1.50 if homeward_bonus else 1.75
        take = payout >= 7.0 and est_hourly >= floor_hr and est_dpm >= floor_dpm

    verdict = "TAKE" if take else "SKIP"
    action = "Take it" if take else "Skip it"
    reason = f"{action}. ${est_hourly:.0f} an hour, ${est_dpm:.2f} a mile, {int(round(wait_min))} minute wait."
    if homeward_bonus and take:
        reason += " Homeward bonus active."

    return {
        "verdict": verdict,
        "confidence": 0.86,
        "est_hourly_usd": est_hourly,
        "est_dollars_per_mile": est_dpm,
        "spoken_reason": reason,
    }


def score_offer(
    raw_ocr_text: str,
    parsed: ParsedOCR,
    wait_min: float,
    traffic_mult: float,
    vehicle_cpm_usd: float,
    current_lat: float | None,
    current_lng: float | None,
    shift_end_iso: str | None,
    captured_at_iso: str | None,
) -> dict[str, Any]:
    if parsed.platform == "roadie":
        deadhead = (
            haversine_miles(current_lat, current_lng, NB_XD_LAT, NB_XD_LNG)
            if (current_lat is not None and current_lng is not None)
            else 0.0
        )
        hotspot_name = "New Brunswick XD"
    else:
        hotspot_name, deadhead = nearest_doordash_hotspot(current_lat, current_lng)

    homeward_bonus = _homeward_bonus_active(shift_end_iso, captured_at_iso)
    base = _deterministic_score(parsed, wait_min, traffic_mult, vehicle_cpm_usd, deadhead, homeward_bonus)
    if base["verdict"] == "TAKE" and parsed.platform != "roadie":
        base["spoken_reason"] += f" Stage {hotspot_name} next."

    if parsed.doc_type != "OFFER_CARD":
        base["deadhead_miles_to_hotspot"] = deadhead
        return base

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or api_key == "your_gemini_api_key_here":
        base["deadhead_miles_to_hotspot"] = deadhead
        return base

    prompt = (
        "You are Overdriver, a concise NJ gig delivery offer scorer optimizing gross $/hr and total gross $. "
        "Return ONLY valid JSON with keys: verdict ('TAKE' or 'SKIP'), confidence (0..1), "
        "est_hourly_usd (number), est_dollars_per_mile (number), spoken_reason (<=18 words, crisp driver TTS).\n"
        f"Platform: {parsed.platform} (roadie_xd={parsed.is_roadie_xd}, stops={parsed.stops})\n"
        f"Baseline estimate: ${base['est_hourly_usd']}/hr, ${base['est_dollars_per_mile']}/mi, "
        f"wait={wait_min}m, traffic_mult={traffic_mult}, vehicle_cpm=${vehicle_cpm_usd}, "
        f"deadhead_to_nb_xd={deadhead}mi, homeward_bonus={homeward_bonus}.\n"
        f"Raw OCR:\n{raw_ocr_text[:900]}"
    )

    try:
        client = genai.Client(api_key=api_key, http_options={"timeout": 1200})
        resp = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
                thinking_config=types.ThinkingConfig(thinking_budget=0),
            ),
        )
        data = json.loads(resp.text or "{}")
        if data.get("verdict") in ("TAKE", "SKIP") and data.get("spoken_reason"):
            return {
                "verdict": data["verdict"],
                "confidence": float(data.get("confidence", base["confidence"])),
                "est_hourly_usd": float(data.get("est_hourly_usd", base["est_hourly_usd"])),
                "est_dollars_per_mile": float(data.get("est_dollars_per_mile", base["est_dollars_per_mile"])),
                "deadhead_miles_to_hotspot": deadhead,
                "spoken_reason": str(data["spoken_reason"])[:180],
            }
    except Exception:
        pass

    base["deadhead_miles_to_hotspot"] = deadhead
    return base
