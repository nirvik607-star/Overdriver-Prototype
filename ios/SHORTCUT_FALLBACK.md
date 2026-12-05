# 2-Block iOS Shortcut Fallback (Tonight's Zero-Risk Backup)

If Xcode Cloud / TestFlight slips past **5:00 PM EST**, build this 2-block Apple Shortcut on your **iPhone 17 Pro** and bind it to your **Floating Persistent Accessibility Button** (`Settings → Accessibility → Touch → AssistiveTouch → ON → Single-Tap → <Shortcut Name>`):

1. **Take Screenshot**
2. **Extract Text from Image** *(built-in Apple Shortcuts action — uses on-device Vision OCR)*
3. **Get Contents of URL**
   - **URL:** `https://<YOUR_CLOUDFLARE_TUNNEL_URL>/v1/ingest`
   - **Method:** `POST`
   - **Headers:**
     - `Authorization`: `Bearer <API_BEARER_TOKEN from .env>`
     - `Content-Type`: `application/json`
   - **Request Body (JSON):**
     - `raw_ocr_text`: `[Text from Screenshot]`
     - `vehicle_cpm_usd`: `0.0` (Number)
     - `source`: `ios_shortcut_fallback`
4. **Get Dictionary Value** (`spoken_reason`) → **Speak Text**
