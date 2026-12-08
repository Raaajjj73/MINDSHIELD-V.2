
import React, { useEffect, useRef, useState } from "react";

const API_BASE = "http://127.0.0.1:8000";
const AUTO_SOS_THRESHOLD = 0.80;

export default function SOSButton({
  patientName = "Raj",
  predictionProbability = null,
  autoEnabled = false,
}) {
  const [sending, setSending] = useState(false);
  const [status, setStatus] = useState("");
  const autoTriggered = useRef(false);

  const getLocation = () =>
    new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject(new Error("Geolocation is not supported."));
        return;
      }

      navigator.geolocation.getCurrentPosition(
        (position) => {
          resolve({
            latitude: position.coords.latitude,
            longitude: position.coords.longitude,
          });
        },
        () => reject(
          new Error("Location permission denied or unavailable.")
        ),
        {
          enableHighAccuracy: true,
          timeout: 15000,
          maximumAge: 0,
        }
      );
    });

  const sendSOS = async (trigger = "MANUAL") => {
    if (sending) return;

    setSending(true);
    setStatus("Getting location and sensor readings...");

    try {
      const [location, sensorResponse] = await Promise.all([
        getLocation(),
        fetch(`${API_BASE}/api/readings/latest`),
      ]);

      if (!sensorResponse.ok) {
        throw new Error("Could not retrieve sensor readings.");
      }

      const sensorData = await sensorResponse.json();

      if (!sensorData.success || !sensorData.reading) {
        throw new Error("No ESP32 sensor readings available.");
      }

      const reading = sensorData.reading;

      const probability =
        trigger === "AUTOMATIC"
          ? Number(predictionProbability)
          : 0;

      const payload = {
        patient_name: patientName,
        reason:
          trigger === "AUTOMATIC"
            ? "AI stress threshold exceeded"
            : "Manual SOS triggered",
        latitude: location.latitude,
        longitude: location.longitude,
        stress_mindset:
          trigger === "AUTOMATIC" ? "STRESS" : "MANUAL SOS",
        ai_probability: probability,
        heart_rate: reading.hr_bpm ?? null,
        hrv: reading.hrv_rmssd_ms ?? null,
        respiration: reading.resp_breaths_min ?? null,
        eda: reading.eda_us ?? null,
        notes: "",
      };

      const endpoint =
        trigger === "AUTOMATIC"
          ? "/sos/automatic"
          : "/sos";

      setStatus("Sending WhatsApp alert...");

      const response = await fetch(`${API_BASE}${endpoint}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.detail || "SOS request failed.");
      }

      if (trigger === "AUTOMATIC" && !result.sent) {
        setStatus(result.message);
      } else {
        setStatus(
          `SOS submitted successfully. Twilio status: ${
            result.whatsapp?.message_status ?? "submitted"
          }`
        );
      }
    } catch (error) {
      setStatus(`SOS failed: ${error.message}`);
    } finally {
      setSending(false);
    }
  };

  useEffect(() => {
    const probability = Number(predictionProbability);

    if (
      !autoEnabled ||
      predictionProbability === null ||
      predictionProbability === undefined ||
      !Number.isFinite(probability) ||
      probability < AUTO_SOS_THRESHOLD
    ) {
      if (
        predictionProbability !== null &&
        predictionProbability !== undefined &&
        Number.isFinite(probability) &&
        probability < AUTO_SOS_THRESHOLD
      ) {
        autoTriggered.current = false;
      }

      return;
    }

    if (!autoTriggered.current) {
      autoTriggered.current = true;
      sendSOS("AUTOMATIC");
    }
  }, [predictionProbability, autoEnabled]);

  return (
    <div className="mindshield-sos">
      <button
        type="button"
        className="mindshield-sos-button"
        onClick={() => sendSOS("MANUAL")}
        disabled={sending}
      >
        {sending ? "SENDING SOS..." : "🚨 MANUAL SOS"}
      </button>

      {status && (
        <p className="mindshield-sos-status" role="status">
          {status}
        </p>
      )}

      <small>
        Automatic SOS: {autoEnabled ? "Enabled" : "Disabled"}
      </small>
    </div>
  );
}
