
import os
import logging

from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException


# ==================================================
# MINDSHIELD V2.0 - TWILIO WHATSAPP SERVICE
# ==================================================

logger = logging.getLogger("mindshield.twilio")

BASE_DIR = Path(__file__).resolve().parents[2]

# Load project root .env
load_dotenv(BASE_DIR / ".env", override=True)


# ==================================================
# ENVIRONMENT CONFIGURATION
# ==================================================

def get_twilio_client():

    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")

    if not account_sid or not auth_token:
        raise RuntimeError(
            "Twilio credentials missing. Check root .env file."
        )

    return Client(account_sid, auth_token)


def get_whatsapp_numbers():

    from_number = os.getenv("TWILIO_PHONE_NUMBER")
    to_number = os.getenv("SOS_PHONE_NUMBER")

    if not from_number or not to_number:
        raise RuntimeError(
            "WhatsApp sender or emergency recipient missing in .env"
        )

    if not from_number.startswith("whatsapp:"):
        raise ValueError(
            "TWILIO_PHONE_NUMBER must start with whatsapp:"
        )

    if not to_number.startswith("whatsapp:"):
        raise ValueError(
            "SOS_PHONE_NUMBER must start with whatsapp:"
        )

    return from_number, to_number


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

        # Convert 0-1 probability to percentage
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

    location_link = build_location_link(
        latitude,
        longitude
    )

    explanation = build_ai_explanation(
        ai_explanation
    )

    if warning_seconds is not None:

        warning_text = (
            f"~{warning_seconds}s to estimated peak"
        )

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
# SEND WHATSAPP SOS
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
        # INITIALIZE TWILIO
        # ------------------------------------------

        client = get_twilio_client()

        from_number, to_number = get_whatsapp_numbers()

        # ------------------------------------------
        # BUILD COMPLETE SOS MESSAGE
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
        # SEND WHATSAPP ONLY
        # NO CONTENT SID
        # NO CONTENT VARIABLES
        # NO SMS FALLBACK
        # ------------------------------------------

        message = client.messages.create(
            body=message_body,
            from_=from_number,
            to=to_number,
        )

        logger.info(
            "MindShield WhatsApp SOS submitted. "
            "SID=%s STATUS=%s",
            message.sid,
            message.status,
        )

        return {
            "success": True,
            "message_sid": message.sid,
            "status": message.status,
            "to": to_number,
            "channel": "WhatsApp",
        }

    except TwilioRestException as error:

        logger.exception(
            "Twilio WhatsApp API error"
        )

        raise RuntimeError(
            f"Twilio error {error.code}: {error.msg}"
        ) from error

    except Exception:

        logger.exception(
            "MindShield WhatsApp SOS failed"
        )

        raise
