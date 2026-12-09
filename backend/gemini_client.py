from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from typing import Any, Literal
from pydantic import BaseModel, ValidationError

from models import ParsedNlSos

try:
    from google import genai
    from google.genai import types
    from google.genai.errors import APIError as GeminiAPIError
except ImportError:  # pragma: no cover - fallback if package absent
    genai = None
    types = None
    GeminiAPIError = RuntimeError

logger = logging.getLogger("sanjeevani5")


class StructuredAgentDecision(BaseModel):
    """Pydantic schema constraining structured JSON reasoning from Gemini."""

    title: str
    message: str
    action_summary: str


class GeminiReasoningClient:
    """Google Gemini API wrapper with deterministic Hybrid Fallback Mode."""

    def __init__(self) -> None:
        """Initialize the Gemini client when GEMINI_API_KEY is configured."""
        self.api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
        self.model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self._client = None
        if self.api_key and genai is not None:
            try:
                self._client = genai.Client(api_key=self.api_key)
            except (GeminiAPIError, ValueError, TypeError, RuntimeError, OSError) as exc:
                logger.warning("Gemini client initialization failed: %s", exc)
                self._client = None

    @property
    def mode(self) -> Literal["GEMINI_LIVE", "HYBRID_FALLBACK"]:
        """Return active reasoning engine mode (live Gemini or heuristic fallback)."""
        return "GEMINI_LIVE" if self._client is not None else "HYBRID_FALLBACK"

    async def generate_reasoning(
        self,
        agent: str,
        scenario: str,
        context: dict[str, Any],
        fallback_title: str,
        fallback_message: str,
    ) -> tuple[str, str, Literal["GEMINI_LIVE", "HYBRID_FALLBACK"]]:
        """Generate structured JSON reasoning via Gemini or fall back cleanly."""
        if self._client is None or types is None:
            return fallback_title, fallback_message, "HYBRID_FALLBACK"

        prompt = (
            f"You are {agent}, an autonomous disaster logistics AI agent in Hyderabad, India.\n"
            f"Scenario: {scenario}\n"
            f"Telemetry Context: {json.dumps(context)}\n"
            "Return concise, mission-control style tactical reasoning (1-2 sentences, <= 210 chars) "
            "referencing exact callsigns, corridors, depots, or ETAs from the telemetry."
        )

        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    self._client.models.generate_content,
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=StructuredAgentDecision,
                        temperature=0.35,
                    ),
                ),
                timeout=2.0,
            )
            raw_text = (response.text or "").strip()
            parsed = StructuredAgentDecision.model_validate_json(raw_text)
            return parsed.title[:70], parsed.message[:260], "GEMINI_LIVE"
        except (
            asyncio.TimeoutError,
            GeminiAPIError,
            ValidationError,
            ValueError,
            TypeError,
            OSError,
            RuntimeError,
        ) as exc:
            logger.warning("Gemini reasoning failed; using hybrid fallback: %s", exc)
            return fallback_title, fallback_message, "HYBRID_FALLBACK"

    async def parse_nl_sos(self, text: str) -> tuple[ParsedNlSos, Literal["GEMINI_LIVE", "HYBRID_FALLBACK"]]:
        """Parse messy natural-language radio/citizen SOS text into structured telemetry."""
        fallback = self._heuristic_parse_nl_sos(text)
        if self._client is None or types is None:
            return fallback, "HYBRID_FALLBACK"

        prompt = (
            "Extract structured emergency logistics data from this Hyderabad, India disaster radio/SOS message.\n"
            f"Message: {text!r}\n"
            "Estimate accurate Hyderabad lat/lng coordinates for the mentioned neighborhood (center ~17.3850, 78.4867), "
            "urgency (CRITICAL, HIGH, or MODERATE), affected population, and quantities for medical_kits, clean_water, "
            "food_rations, and power_packs."
        )
        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    self._client.models.generate_content,
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=ParsedNlSos,
                        temperature=0.2,
                    ),
                ),
                timeout=2.0,
            )
            parsed = ParsedNlSos.model_validate_json((response.text or "").strip())
            return parsed, "GEMINI_LIVE"
        except (
            asyncio.TimeoutError,
            GeminiAPIError,
            ValidationError,
            ValueError,
            TypeError,
            OSError,
            RuntimeError,
        ) as exc:
            logger.warning("Gemini SOS parsing failed; using heuristic fallback: %s", exc)
            return fallback, "HYBRID_FALLBACK"

    @staticmethod
    def _heuristic_parse_nl_sos(text: str) -> ParsedNlSos:
        lower = text.lower()
        landmarks: list[tuple[str, str, float, float]] = [
            ("begumpet", "Begumpet Sector", 17.4440, 78.4665),
            ("banjara", "Banjara Hills", 17.4156, 78.4347),
            ("ameerpet", "Ameerpet Junction", 17.4375, 78.4482),
            ("mehdipatnam", "Mehdipatnam Corridor", 17.3958, 78.4312),
            ("charminar", "Charminar Relief Camp", 17.3616, 78.4747),
            ("kukatpally", "Kukatpally Community Shelter", 17.4948, 78.3996),
            ("lb nagar", "LB Nagar Medical Camp", 17.3457, 78.5522),
            ("shamshabad", "Shamshabad Evacuation Center", 17.2403, 78.4294),
            ("secunderabad", "Secunderabad Sector", 17.4399, 78.4983),
            ("gachibowli", "Gachibowli Sector", 17.4401, 78.3489),
            ("hitech", "HITEC City", 17.4435, 78.3772),
            ("uppal", "Uppal Sector", 17.4058, 78.5591),
            ("musi", "Musi Riverfront", 17.3725, 78.5085),
        ]
        loc_name, lat, lng = "Hyderabad Central Zone", 17.4126, 78.4580
        for key, name, la, ln in landmarks:
            if key in lower:
                loc_name, lat, lng = name, la, ln
                break

        pop_match = re.search(r"\b(\d{2,4})\b", lower)
        pop = int(pop_match.group(1)) if pop_match else 200
        pop = max(25, min(5000, pop))

        is_critical = any(
            k in lower for k in ("flood", "stranded", "insulin", "critical", "sos", "collapse", "bleed", "emergency")
        )
        urgency: Literal["CRITICAL", "HIGH", "MODERATE"] = (
            "CRITICAL" if is_critical else ("HIGH" if "outage" in lower or "urgent" in lower else "MODERATE")
        )

        med_kits = 35 if any(k in lower for k in ("insulin", "med", "clinic", "hospital", "doctor")) else 15
        water = 240 if any(k in lower for k in ("water", "flood", "stranded", "thirst")) else 80
        food = 180 if any(k in lower for k in ("food", "ration", "stranded", "hungry")) else 60
        power = 30 if any(k in lower for k in ("power", "outage", "battery", "generator", "blackout")) else 10

        return ParsedNlSos(
            location_name=loc_name,
            lat=lat,
            lng=lng,
            urgency=urgency,
            population_affected=pop,
            medical_kits=med_kits,
            clean_water=water,
            food_rations=food,
            power_packs=power,
            summary=text.strip()[:140],
        )
