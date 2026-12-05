"""Overdriver v1 FastAPI Backend."""

from __future__ import annotations

import os
import sqlite3
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

from .db import get_db_path, init_db, lookup_merchant_context, record_long_wait
from .router import route_ocr
from .scorer import score_offer

load_dotenv()

IRS_RATE_H2_2026 = 0.76
VALID_REFERRALS = {"TESLA100", "HOURLY", "MALL"}


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Overdriver API", version="1.0.0", lifespan=lifespan)


def verify_bearer(authorization: str | None = Header(default=None)) -> None:
    expected = os.getenv("API_BEARER_TOKEN", "").strip()
    if not expected:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    token = authorization[len("Bearer ") :].strip()
    if token != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid bearer token")


class IngestRequest(BaseModel):
    raw_ocr_text: str = Field(..., min_length=1)
    platform: Literal["doordash", "ubereats", "roadie", "unknown"] | None = None
    shift_id: str | None = None
    vehicle_cpm_usd: float = 0.0
    home_lat: float = 40.315
    home_lng: float = -74.246
    current_lat: float | None = None
    current_lng: float | None = None
    shift_end_iso: str | None = None
    captured_at_iso: str | None = None
    source: str = "ios_app_intent"


class IngestResponse(BaseModel):
    ingest_id: str
    platform: str
    doc_type: str
    verdict: Literal["TAKE", "SKIP", "LOGGED"]
    confidence: float
    est_hourly_usd: float
    est_dollars_per_mile: float
    deadhead_miles_to_hotspot: float
    spoken_reason: str


class FeedbackRequest(BaseModel):
    ingest_id: str
    feedback_type: Literal["LONG_WAIT", "ACCEPTED", "DECLINED", "OTHER"]
    merchant_name: str | None = None
    notes: str | None = None
    created_at_iso: str | None = None


class ReferralRequest(BaseModel):
    code: str
    device_id: str | None = None
    applied_at_iso: str | None = None


class ShiftRequest(BaseModel):
    action: Literal["start", "update", "stop"]
    shift_id: str | None = None
    vehicle_cpm_usd: float = 0.0
    shift_goal_usd: float = 120.0
    shift_earned_usd: float = 0.0
    miles_driven: float = 0.0
    irs_tax_shield_usd: float | None = None
    shift_end_iso: str | None = None
    timestamp_iso: str | None = None


@app.get("/")
def root() -> dict[str, object]:
    return {
        "status": "ok",
        "service": "overdriver",
        "endpoints": ["/health", "/v1/ingest", "/v1/feedback", "/v1/referral", "/v1/shifts"],
    }


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "overdriver"}


@app.post("/v1/ingest", response_model=IngestResponse, dependencies=[Depends(verify_bearer)])
def ingest(req: IngestRequest) -> IngestResponse:
    parsed = route_ocr(req.raw_ocr_text, req.platform)
    _, wait_min, traffic_mult = lookup_merchant_context(req.raw_ocr_text)
    scored = score_offer(
        raw_ocr_text=req.raw_ocr_text,
        parsed=parsed,
        wait_min=wait_min,
        traffic_mult=traffic_mult,
        vehicle_cpm_usd=req.vehicle_cpm_usd,
        current_lat=req.current_lat,
        current_lng=req.current_lng,
        shift_end_iso=req.shift_end_iso,
        captured_at_iso=req.captured_at_iso,
    )

    ingest_id = str(uuid.uuid4())
    now_iso = req.captured_at_iso or datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(get_db_path()) as conn:
        conn.execute(
            """
            INSERT INTO ingests (
                ingest_id, platform, doc_type, verdict, confidence,
                est_hourly_usd, est_dollars_per_mile, deadhead_miles_to_hotspot,
                spoken_reason, raw_ocr_text, shift_id, source, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ingest_id,
                parsed.platform,
                parsed.doc_type,
                scored["verdict"],
                scored["confidence"],
                scored["est_hourly_usd"],
                scored["est_dollars_per_mile"],
                scored["deadhead_miles_to_hotspot"],
                scored["spoken_reason"],
                req.raw_ocr_text,
                req.shift_id,
                req.source,
                now_iso,
            ),
        )
        conn.commit()

    return IngestResponse(
        ingest_id=ingest_id,
        platform=parsed.platform,
        doc_type=parsed.doc_type,
        verdict=scored["verdict"],
        confidence=scored["confidence"],
        est_hourly_usd=scored["est_hourly_usd"],
        est_dollars_per_mile=scored["est_dollars_per_mile"],
        deadhead_miles_to_hotspot=scored["deadhead_miles_to_hotspot"],
        spoken_reason=scored["spoken_reason"],
    )


@app.post("/v1/feedback", dependencies=[Depends(verify_bearer)])
def feedback(req: FeedbackRequest) -> dict[str, str]:
    feedback_id = str(uuid.uuid4())
    now_iso = req.created_at_iso or datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(get_db_path()) as conn:
        conn.execute(
            """
            INSERT INTO feedback (feedback_id, ingest_id, feedback_type, merchant_name, notes, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (feedback_id, req.ingest_id, req.feedback_type, req.merchant_name, req.notes, now_iso),
        )
        conn.commit()

    if req.feedback_type == "LONG_WAIT":
        record_long_wait(req.merchant_name)

    return {"status": "ok", "feedback_id": feedback_id}


@app.post("/v1/referral", dependencies=[Depends(verify_bearer)])
def referral(req: ReferralRequest) -> dict[str, object]:
    code = req.code.strip().upper()
    valid = code in VALID_REFERRALS
    now_iso = req.applied_at_iso or datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(get_db_path()) as conn:
        conn.execute(
            "INSERT INTO referrals (code, valid, device_id, applied_at) VALUES (?, ?, ?, ?)",
            (code, 1 if valid else 0, req.device_id, now_iso),
        )
        conn.commit()
    return {"status": "ok", "code": code, "valid": valid}


@app.post("/v1/shifts", dependencies=[Depends(verify_bearer)])
def shifts(req: ShiftRequest) -> dict[str, object]:
    now_iso = req.timestamp_iso or datetime.now(timezone.utc).isoformat()
    shield = (
        req.irs_tax_shield_usd
        if req.irs_tax_shield_usd is not None
        else round(req.miles_driven * IRS_RATE_H2_2026, 2)
    )
    shift_id = req.shift_id or str(uuid.uuid4())
    status_val = "stopped" if req.action == "stop" else "active"

    with sqlite3.connect(get_db_path()) as conn:
        if req.action == "start":
            conn.execute(
                """
                INSERT INTO shifts (
                    shift_id, status, vehicle_cpm_usd, shift_goal_usd, shift_earned_usd,
                    miles_driven, irs_tax_shield_usd, shift_end_iso, started_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    shift_id,
                    status_val,
                    req.vehicle_cpm_usd,
                    req.shift_goal_usd,
                    req.shift_earned_usd,
                    req.miles_driven,
                    shield,
                    req.shift_end_iso,
                    now_iso,
                    now_iso,
                ),
            )
        else:
            conn.execute(
                """
                UPDATE shifts
                SET status = ?, vehicle_cpm_usd = ?, shift_goal_usd = ?, shift_earned_usd = ?,
                    miles_driven = ?, irs_tax_shield_usd = ?, shift_end_iso = ?, updated_at = ?
                WHERE shift_id = ?
                """,
                (
                    status_val,
                    req.vehicle_cpm_usd,
                    req.shift_goal_usd,
                    req.shift_earned_usd,
                    req.miles_driven,
                    shield,
                    req.shift_end_iso,
                    now_iso,
                    shift_id,
                ),
            )
        conn.commit()

    return {
        "status": "ok",
        "shift_id": shift_id,
        "irs_rate_per_mile": IRS_RATE_H2_2026,
        "irs_tax_shield_usd": shield,
    }
