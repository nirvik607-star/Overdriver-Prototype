"""Tests for Overdriver v1 FastAPI backend and <5ms regex router."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.router import route_ocr

FIXTURES_PATH = Path(__file__).resolve().parent / "fixtures" / "offers.json"


def test_router_under_5ms_and_fixtures() -> None:
    fixtures = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
    for fx in fixtures:
        t0 = time.perf_counter()
        parsed = route_ocr(fx["raw_ocr_text"])
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert elapsed_ms < 5.0, f"Router took {elapsed_ms:.2f}ms"
        assert parsed.platform == fx["platform"]
        assert parsed.doc_type == fx["doc_type"]


def test_api_endpoints(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "test_overdriver.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setenv("API_BEARER_TOKEN", "test-token")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200

        unauth = client.post("/v1/referral", json={"code": "TESLA100"})
        assert unauth.status_code == 401

        headers = {"Authorization": "Bearer test-token"}

        ref_resp = client.post("/v1/referral", json={"code": "TESLA100"}, headers=headers)
        assert ref_resp.status_code == 200
        assert ref_resp.json()["valid"] is True

        shift_resp = client.post(
            "/v1/shifts",
            json={"action": "start", "vehicle_cpm_usd": 0.0, "shift_goal_usd": 150.0, "miles_driven": 10.0},
            headers=headers,
        )
        assert shift_resp.status_code == 200
        shift_id = shift_resp.json()["shift_id"]
        assert shift_resp.json()["irs_tax_shield_usd"] == 7.6

        ingest_resp = client.post(
            "/v1/ingest",
            json={
                "raw_ocr_text": "Roadie XD Cross-Dock\nNew Brunswick, NJ\n$148.00 • 54.2 miles • 3 hrs 30 mins • 18 stops\nSubmit Offer",
                "shift_id": shift_id,
                "current_lat": 40.315,
                "current_lng": -74.246,
            },
            headers=headers,
        )
        assert ingest_resp.status_code == 200
        data = ingest_resp.json()
        assert data["platform"] == "roadie"
        assert data["doc_type"] == "OFFER_CARD"
        assert data["verdict"] == "TAKE"
        ingest_id = data["ingest_id"]

        fb_resp = client.post(
            "/v1/feedback",
            json={"ingest_id": ingest_id, "feedback_type": "LONG_WAIT", "merchant_name": "Chipotle"},
            headers=headers,
        )
        assert fb_resp.status_code == 200
