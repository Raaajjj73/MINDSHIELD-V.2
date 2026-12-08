
import os
import logging
from pathlib import Path

from dotenv import load_dotenv
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException


# --------------------------------------------------
# LOGGING
# --------------------------------------------------

logger = logging.getLogger("mindshield.twilio")


# --------------------------------------------------
# ENVIRONMENT CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[2]

load_dotenv(
    BASE_DIR / ".env",
    override=True
)


# --------------------------------------------------
# TWILIO CLIENT
# --------------------------------------------------

def get_twilio_client():

    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")

    if not account_sid or not auth_token:
        raise ValueError(
            "Twilio credentials are missing. "
            "Check the root .env file."
        )

    return Client(
        account_sid,
        auth_token
    )


# --------------------------------------------------
# FORMAT SENSOR VALUES
# --------------------------------------------------

def format_value(value, unit=""):

    if value is None:
        return "N/A"

    try:
        return f"{float(value):g}{unit}"
    except (ValueError, TypeError):
        return f"{value}{unit}"


# --------------------------------------------------
# FORMAT EMERGENCY MESSAGE
# --------------------------------------------------

def create_sos_message(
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
    warning_seconds,
):

    location_link = (
        "https://www.openstreetmap.org/"
        f"?mlat={latitude}&mlon={longitude}"
        f"#map=18/{latitude}/{longitude}"
    )

    message_body = (
        "🚨 MINDSHIELD EMERGENCY ALERT 🚨\n\n"

        f"Patient: {patient_name}\n"
        f"Reason: {reason}\n"
        f"Status: {stress_mindset}\n"

        f"AI Stress Probability: "
        f"{ai_probability * 100:.1f}%\n\n"

        "PHYSIOLOGICAL READINGS\n"

        f"Heart Rate: {format_value(heart_rate, ' bpm')}\n"
        f"HRV: {format_value(hrv, ' ms')}\n"
        f"Respiration: {format_value(respiration, '/min')}\n"
        f"EDA: {format_value(eda, ' μS')}\n\n"

        f"Countdown: "
        f"{warning_seconds if warning_seconds is not None else 'N/A'} seconds\n\n"

        f"Notes: {notes or 'None'}\n\n"

        "📍 LIVE LOCATION\n"
        f"{location_link}\n\n"

        "Please check on the patient immediately."
    )

    return message_body, location_link


# --------------------------------------------------
# SEND WHATSAPP ALERT
# --------------------------------------------------

def send_whatsapp_alert(
    client,
    message_body
):

    wa_from = os.getenv("TWILIO_PHONE_NUMBER")
    wa_to = os.getenv("SOS_PHONE_NUMBER")

    if not wa_from or not wa_to:
        raise ValueError(
            "WhatsApp sender or recipient is missing."
        )

    if not wa_from.startswith("whatsapp:"):
        raise ValueError(
            "TWILIO_PHONE_NUMBER must start with whatsapp:"
        )

    if not wa_to.startswith("whatsapp:"):
        raise ValueError(
            "SOS_PHONE_NUMBER must start with whatsapp:"
        )

    message = client.messages.create(
        body=message_body,
        from_=wa_from,
        to=wa_to
    )

    logger.info(
        "WhatsApp alert submitted. SID: %s Status: %s",
        message.sid,
        message.status
    )

    return {
        "success": True,
        "sid": message.sid,
        "status": message.status,
        "recipient": wa_to
    }


# --------------------------------------------------
# SEND SMS ALERT
# --------------------------------------------------

def send_sms_alert(
    client,
    message_body
):

    sms_from = os.getenv("TWILIO_SMS_FROM")
    sms_to = os.getenv("SOS_SMS_TO")

    if not sms_from or not sms_to:
        raise ValueError(
            "SMS sender or recipient is missing."
        )

    if (
        sms_from.startswith("whatsapp:")
        or sms_to.startswith("whatsapp:")
    ):
        raise ValueError(
            "SMS numbers must not contain whatsapp: prefix."
        )

    message = client.messages.create(
        body=message_body,
        from_=sms_from,
        to=sms_to
    )

    logger.info(
        "SMS alert submitted. SID: %s Status: %s",
        message.sid,
        message.status
    )

    return {
        "success": True,
        "sid": message.sid,
        "status": message.status,
        "recipient": sms_to
    }


# --------------------------------------------------
# MAIN SOS FUNCTION
# --------------------------------------------------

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

    logger.info(
        "Processing MindShield SOS for %s",
        patient_name
    )

    # Validate GPS coordinates

    if not (-90 <= latitude <= 90):
        raise ValueError("Invalid latitude.")

    if not (-180 <= longitude <= 180):
        raise ValueError("Invalid longitude.")

    if not (0 <= ai_probability <= 1):
        raise ValueError(
            "AI probability must be between 0 and 1."
        )

    # Generate emergency message

    message_body, location_link = create_sos_message(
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
        warning_seconds=warning_seconds
    )

    # Initialize Twilio

    client = get_twilio_client()

    results = {}

    # --------------------------------------------------
    # WHATSAPP
    # --------------------------------------------------

    try:

        results["whatsapp"] = send_whatsapp_alert(
            client,
            message_body
        )

    except Exception as exc:

        logger.exception(
            "WhatsApp alert failed."
        )

        results["whatsapp"] = {
            "success": False,
            "error": str(exc)
        }

    # --------------------------------------------------
    # SMS
    # --------------------------------------------------

    try:

        results["sms"] = send_sms_alert(
            client,
            message_body
        )

    except Exception as exc:

        logger.exception(
            "SMS alert failed."
        )

        results["sms"] = {
            "success": False,
            "error": str(exc)
        }

    # --------------------------------------------------
    # FINAL RESULT
    # --------------------------------------------------

    successful = sum(
        1
        for result in results.values()
        if result["success"]
    )

    if successful == 0:

        raise RuntimeError(
            f"All SOS notification channels failed: {results}"
        )

    logger.info(
        "SOS completed. Successful channels: %s/2",
        successful
    )

    return {
        "success": successful == 2,
        "partial_success": successful == 1,
        "successful_channels": successful,
        "total_channels": 2,
        "channels": results,
        "location_link": location_link
    }
