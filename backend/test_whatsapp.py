
import os
from pathlib import Path
import twilio

from dotenv import load_dotenv
from twilio.rest import Client

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env", override=True)

client = Client(
    os.getenv("TWILIO_ACCOUNT_SID"),
    os.getenv("TWILIO_AUTH_TOKEN")
)

print("Twilio SDK version:", twilio.__version__)

original_request = client.http_client.request

def debug_request(method, url, params=None, data=None, headers=None, **kwargs):
    print("\n--- OUTGOING TWILIO REQUEST ---")
    print("Method:", method)

    if isinstance(data, dict):
        keys = list(data.keys())
    elif isinstance(data, list):
        keys = [item[0] for item in data if isinstance(item, tuple)]
    else:
        keys = []

    print("Parameter names:", keys)
    print("ContentSid included:", any(k.lower() == "contentsid" for k in keys))
    print("ContentVariables included:", any(k.lower() == "contentvariables" for k in keys))
    print("------------------------------\n")

    return original_request(
        method, url,
        params=params,
        data=data,
        headers=headers,
        **kwargs
    )

client.http_client.request = debug_request

message = client.messages.create(
    body="MindShield WhatsApp connection test.",
    from_=os.getenv("TWILIO_PHONE_NUMBER"),
    to=os.getenv("SOS_PHONE_NUMBER")
)

print("Message SID:", message.sid)
print("Message status:", message.status)
