
import os
import logging
import requests

from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv


# ==================================================
# MINDSHIELD V2.0 - META WHATSAPP CLOUD API SERVICE
# ==================================================

logger = logging.getLogger("mindshield.whatsapp")

BASE_DIR = Path(__file__).resolve().parents[2]

# Load project root .env
load_dotenv(BASE_DIR / ".env", override=True)
print("ENV FILE:", BASE_DIR / ".env")
print("META TOKEN FOUND:", bool(os.getenv("META_WHATSAPP_ACCESS_TOKEN")))


# ==================================================
# ENVIRONMENT CONFIGURATION
# ==================================================

def get_meta_config():

    access_token = os.getenv("META_WHATSAPP_ACCESS_TOKEN")
    phone_number_id = os.getenv("META_PHONE_NUMBER_ID")
    to_number = os.getenv("SOS_PHONE_NUMBER")
    api_version = os.getenv("META_GRAPH_API_VERSION", "v27.0")

    if not access_token:
        raise RuntimeError("Meta access token missing in root .env")

    if not phone_number_id:
        raise RuntimeError("Meta phone number ID missing in root .env")

    if not to_number:
        raise RuntimeError("SOS recipient number missing in root .env")

    # Remove WhatsApp prefix if copied from old Twilio settings
    to_number = to_number.replace("whatsapp:", "").strip()

    return access_token, phone_number_id, to_number, api_version


# ==================================================
# HELPER FUNCTIONS
# ==================================================

def safe_value(value, default="N/A"):

    if value is None or value == "":
        return default

    return str(value)


def get_ai_severity(probability):

    try:

        probability = float(probability)

        if probability <= 1:
            probability *= 100

        if probability >= 75:
            level = "HIGH"
        elif probability >= 40:
            level = "MODERATE"
        else:
            level = "LOW"

        return f"{level} (p={probability / 100:.2f})"

    except (ValueError, TypeError):

        return "UNKNOWN"


def build_location_link(latitude, longitude):

    if latitude is None or longitude is None:
        return "Location unavailable"

    return (
        "https://www.openstreetmap.org/"
        f"?mlat={latitude}&mlon={longitude}"
        f"#map=18/{latitude}/{longitude}"
    )


def build_ai_explanation(ai_explanation):

    if not ai_explanation:
        return "AI explanation unavailable"

    if isinstance(ai_explanation, list):

        return "\n".join(
            f"  {item}" for item in ai_explanation
        )

    return str(ai_explanation)


def build_timestamp():

    return datetime.now().astimezone().strftime(
        "%m/%d/%Y, %I:%M:%S %p"
    ).lstrip("0")


# ==================================================
# MINDSHIELD SOS MESSAGE
# ==================================================

def build_sos_message(
    patient_name,
    reason,
    latitude,
    longitude,
    stress_mindset,
    ai_probability,
    heart_rate,
    hrv,
    respiration,
    eda,
    notes,
    ai_explanation,
    warning_seconds,
):

    location_link = build_location_link(latitude, longitude)

    explanation = build_ai_explanation(ai_explanation)

    if warning_seconds is not None:
        warning_text = f"~{warning_seconds}s to estimated peak"
    else:
        warning_text = "Manual SOS trigger"

    timestamp = build_timestamp()

    message_body = f"""🤖 AUTO-TRIGGERED — MINDSHIELD v2.0

Patient: {safe_value(patient_name, "Patient")}
🧠 Stress Mindset: {safe_value(stress_mindset)}
⚠️ AI Severity: {get_ai_severity(ai_probability)}

❤️ Heart Rate: {safe_value(heart_rate)} bpm
📊 HRV: {safe_value(hrv)} ms
🌬️ Respiration: {safe_value(respiration)}/min
⚡ EDA: {safe_value(eda)} μS

📝 Reason: {safe_value(reason)}
Notes: {safe_value(notes)}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
🔍 AI EXPLANATION (top drivers):
{explanation}

⏱ Pre-Attack Warning: {warning_text}

📍 Location:
{location_link}

🕐 {timestamp}"""

    return message_body


# ==================================================
# SEND WHATSAPP USING META CLOUD API
# ==================================================

def send_sos_sms(
    patient_name,
    reason,
    latitude,
    longitude,
    stress_mindset="UNKNOWN",
    ai_probability=0.0,
    heart_rate=None,
    hrv=None,
    respiration=None,
    eda=None,
    notes="",
    ai_explanation=None,
    warning_seconds=None,
):

    try:

        # ------------------------------------------
        # GET META CONFIGURATION
        # ------------------------------------------

        access_token, phone_number_id, to_number, api_version = (
            get_meta_config()
        )

        # ------------------------------------------
        # BUILD SOS MESSAGE
        # ------------------------------------------

        message_body = build_sos_message(
            patient_name=patient_name,
            reason=reason,
            latitude=latitude,
            longitude=longitude,
            stress_mindset=stress_mindset,
            ai_probability=ai_probability,
            heart_rate=heart_rate,
            hrv=hrv,
            respiration=respiration,
            eda=eda,
            notes=notes,
            ai_explanation=ai_explanation,
            warning_seconds=warning_seconds,
        )

        # ------------------------------------------
        # META WHATSAPP CLOUD API REQUEST
        # ------------------------------------------

        url = (
            f"https://graph.facebook.com/"
            f"{api_version}/{phone_number_id}/messages"
        )

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_number,
            "type": "text",
            "text": {
                "preview_url": True,
                "body": message_body,
            },
        }

        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=30,
        )

        # ------------------------------------------
        # HANDLE META API ERRORS
        # ------------------------------------------

        try:
            result = response.json()
        except ValueError:
            result = {"error": {"message": response.text}}

        if not response.ok:

            error_info = result.get("error", {})

            error_message = error_info.get(
                "message",
                "Unknown Meta API error"
            )

            error_code = error_info.get("code", "Unknown")

            logger.error(
                "Meta WhatsApp API error: %s | Code: %s",
                error_message,
                error_code,
            )

            raise RuntimeError(
                f"Meta WhatsApp error {error_code}: {error_message}"
            )

        # ------------------------------------------
        # SUCCESS RESPONSE
        # ------------------------------------------

        messages = result.get("messages", [])

        if not messages:
            raise RuntimeError(
                "Meta API returned no WhatsApp message ID."
            )

        message_id = messages[0].get("id")

        logger.info(
            "MindShield WhatsApp SOS accepted by Meta. "
            "Message ID=%s",
            message_id,
        )

        return {
            "success": True,
            "message_sid": message_id,
            "status": "accepted",
            "to": to_number,
            "channel": "WhatsApp",
        }

    except Exception:

        logger.exception(
            "MindShield Meta WhatsApp SOS failed"
        )

        raise
