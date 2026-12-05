# Overdriver v1 — Shared OpenAPI & JSON Interface Contract (`SPEC.md`)

**Project:** Overdriver: Delivery Copilot  
**Bundle ID:** `com.nirvikpatel.overdriver` | **App Group:** `group.com.nirvikpatel.overdriver`  
**Apple Team ID:** `VU395MB77R` | **Toolchain:** `Xcode 26+` / `iOS 26+` SDK (`ITSAppUsesNonExemptEncryption = NO`)  
**Hot-Path SLA:** `< 1.5s` end-to-end on `POST /v1/ingest` (zero external third-party API calls on the hot path; local SQLite + `seed_waits.json` + `gemini-3.5-flash-lite` with `thinking: minimal`).

---

## 1. Monorepo Directory Contract

```text
overdriver/
├── SPEC.md                  # This contract
├── .env.example             # GEMINI_API_KEY, DATABASE_URL, API_BEARER_TOKEN
├── backend/                 # FastAPI app, <5ms regex doc router, SQLite overdriver.db, gemini-3.5-flash-lite scorer
│   └── seed_waits.json      # Marlboro / Freehold slow-merchant wait estimates
├── ios/
│   ├── Capture/             # ScoreOfferIntent (AppIntents + Apple Vision VNRecognizeTextRequest OCR)
│   └── App/                 # SwiftUI dashboard, CLLocationManager GPS mileage, PiP onboarding, AVSpeechSynthesizer TTS
└── tests/
    └── fixtures/offers.json # Real DoorDash / UberEats / Roadie OCR dumps
```

---

## 2. Shared Enums & Constants

- **`platform`:** `"doordash"` | `"ubereats"` | `"roadie"` | `"unknown"`
  - Note: `"roadie"` covers both standard Roadie gigs and **Roadie XD** multi-stop offer cards (treated as multi-stop offer cards in v1).
- **`doc_type`:** `"OFFER_CARD"` | `"EARNINGS_SUMMARY"` | `"RECEIPT"`
- **`verdict`:** `"TAKE"` | `"SKIP"` | `"LOGGED"`
- **IRS Mileage Tax Shield (H2 2026):** `$0.76/mi`
- **Vehicle OpEx Mode (`vehicle_cpm_usd`):** Defaults to `0.00` (2018 VW Tiguan TSI cash/telemetry phase; configurable in Shift Dashboard).
- **Homeward Gravity Bonus:** `45` minutes before shift end-time toward Marlboro Township, NJ (`07746`).
- **Local Traffic Multipliers:** Route 9, Route 18, Freehold Raceway Mall corridors.
- **Referral Codes (v1):** `TESLA100`, `HOURLY`, `MALL`.

---

## 3. Authentication

All `/v1/*` endpoints require HTTP Bearer authentication:
```http
Authorization: Bearer <API_BEARER_TOKEN>
```

---

## 4. Endpoints

### `POST /v1/ingest`
Routes `raw_ocr_text` via `<5ms` Python regex into `OFFER_CARD` | `EARNINGS_SUMMARY` | `RECEIPT`, enriches `<2ms` from local SQLite (`overdriver.db`) + `seed_waits.json` + local corridor traffic multiplier, and scores `OFFER_CARD` via `gemini-3.5-flash-lite` (`thinking: minimal`).

**Request JSON:**
```json
{
  "raw_ocr_text": "string (required)",
  "platform": "doordash | ubereats | roadie | unknown (optional hint; regex auto-detects)",
  "shift_id": "string (optional)",
  "vehicle_cpm_usd": 0.0,
  "home_lat": 40.315,
  "home_lng": -74.246,
  "current_lat": 40.289,
  "current_lng": -74.279,
  "shift_end_iso": "2026-12-05T20:30:00-05:00",
  "captured_at_iso": "2026-12-05T17:12:00-05:00",
  "source": "ios_app_intent | ios_shortcut_fallback"
}
```

**Response JSON (`200 OK`):**
```json
{
  "ingest_id": "uuid",
  "platform": "doordash | ubereats | roadie | unknown",
  "doc_type": "OFFER_CARD | EARNINGS_SUMMARY | RECEIPT",
  "verdict": "TAKE | SKIP | LOGGED",
  "confidence": 0.92,
  "est_hourly_usd": 26.40,
  "est_dollars_per_mile": 2.15,
  "deadhead_miles_to_hotspot": 1.4,
  "spoken_reason": "Take it. $26 an hour, $2.15 a mile, short wait on Route 9."
}
```

---

### `POST /v1/feedback`
Logs 1-tap driver feedback (e.g. `LONG_WAIT`) to update local merchant wait estimates in SQLite.

**Request JSON:**
```json
{
  "ingest_id": "uuid",
  "feedback_type": "LONG_WAIT | ACCEPTED | DECLINED | OTHER",
  "merchant_name": "string (optional)",
  "notes": "string (optional)",
  "created_at_iso": "2026-12-05T17:20:00-05:00"
}
```

**Response JSON (`200 OK`):**
```json
{
  "status": "ok",
  "feedback_id": "uuid"
}
```

---

### `POST /v1/referral`
Records referral code entry (`TESLA100`, `HOURLY`, `MALL`) for attribution and onboarding funnel tracking.

**Request JSON:**
```json
{
  "code": "TESLA100",
  "device_id": "string (optional)",
  "applied_at_iso": "2026-12-05T16:45:00-05:00"
}
```

**Response JSON (`200 OK`):**
```json
{
  "status": "ok",
  "code": "TESLA100",
  "valid": true
}
```

---

### `POST /v1/shifts`
Starts, updates, or stops a driving shift with GPS mileage, `$0.76/mi` IRS tax shield calculation, `vehicle_cpm_usd`, and shift goal/earned/end-time.

**Request JSON:**
```json
{
  "action": "start | update | stop",
  "shift_id": "string (optional on start; required on update/stop)",
  "vehicle_cpm_usd": 0.0,
  "shift_goal_usd": 120.0,
  "shift_earned_usd": 0.0,
  "miles_driven": 0.0,
  "irs_tax_shield_usd": 0.0,
  "shift_end_iso": "2026-12-05T20:30:00-05:00",
  "timestamp_iso": "2026-12-05T17:00:00-05:00"
}
```

**Response JSON (`200 OK`):**
```json
{
  "status": "ok",
  "shift_id": "uuid",
  "irs_rate_per_mile": 0.76,
  "irs_tax_shield_usd": 0.0
}
```
