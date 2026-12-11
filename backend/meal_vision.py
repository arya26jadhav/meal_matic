"""
Reads a meal photo with a vision LLM: which foods are on the plate, rough quantity and nutrition,
and whether each component of the PLANNED menu is visible.

Same providers / keys as attendance_ocr.py (GEMINI_API_KEY or ANTHROPIC_API_KEY). Optional:
  MEAL_VISION_PROVIDER   "gemini" | "anthropic"  (default: same rule as attendance_ocr)
  MEAL_VISION_MODEL      override the model of the chosen provider

The model only REPORTS what it sees; the score is computed in meal_scoring.py.
"""
import asyncio
import base64
import json
import logging
import os
from typing import List, Literal, Optional

from fastapi import HTTPException
from pydantic import BaseModel

from attendance_ocr import (DEFAULT_ANTHROPIC_MODEL, DEFAULT_GEMINI_MODELS, _prepare_image)

log = logging.getLogger("meal_vision")


class ItemEstimate(BaseModel):
    name: str
    estimated_grams: Optional[float] = None
    calories: Optional[float] = None
    protein_g: Optional[float] = None
    iron_mg: Optional[float] = None
    calcium_mg: Optional[float] = None
    confidence: Literal["high", "medium", "low"]


class ComponentCheck(BaseModel):
    component: str
    status: Literal["present", "partial", "missing", "unclear"]
    note: str


class UnexpectedItem(BaseModel):
    name: str
    kind: Literal["extra", "substitute"]


class MealPhotoResult(BaseModel):
    # Field order matters: the model describes the plate BEFORE it compares it with the plan.
    photo_type: Literal["single_plate", "multiple_plates", "bulk_container", "not_food", "unclear"]
    image_quality: Literal["good", "fair", "poor"]
    items: List[ItemEstimate]
    portion: Literal["very_small", "small", "adequate", "large"]
    expected_check: List[ComponentCheck]
    unexpected_items: List[UnexpectedItem]
    notes: str


def _inline_refs(schema: dict) -> dict:
    """Pydantic emits $defs/$ref; inline them so any tool-schema validator accepts it."""
    defs = schema.get("$defs", {})

    def walk(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return walk(defs[node["$ref"].split("/")[-1]])
            return {k: walk(v) for k, v in node.items() if k not in ("$defs", "title", "default")}
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


_TOOL = {
    "name": "report_meal",
    "description": "Report what the meal photo shows and how it compares with the planned menu.",
    "input_schema": _inline_refs(MealPhotoResult.model_json_schema()),
}


def build_prompt(meal_name: Optional[str], components: List[str]) -> str:
    p = (
        "This is a photo of a school mid-day meal served to children in India. "
        "Analyse it and report through the schema, in this order.\n\n"
        "STEP 1 - describe only what you can SEE, ignoring any menu:\n"
        "- photo_type: one plate, several plates, a bulk container/pot, not food, or unclear.\n"
        "- items: every distinct food on ONE typical serving (if several plates or a pot are shown, "
        "estimate for one child's serving). For each: estimated cooked weight in grams and its "
        "calories (kcal), protein (g), iron (mg) and calcium (mg). Always give numbers for all four, "
        "using standard Indian food composition values; do not leave them null.\n"
        "- portion: is the serving very_small, small, adequate or large for a school-age child.\n"
        "- image_quality: poor if blurry/dark/cropped so that you are guessing.\n\n"
    )
    if components:
        p += (
            f"STEP 2 - the planned menu is \"{meal_name}\". Its components are: "
            + ", ".join(components) + ".\n"
            "- expected_check: one entry per component above (use the exact name). present = clearly "
            "visible; partial = visible but much less than a normal share; missing = not on the plate; "
            "unclear = cannot be judged from this photo (hidden in a mixed dish, poor image). "
            "Components are raw ingredients, so cooked forms count: rice -> cooked rice, wheat -> roti/chapati, "
            "dal -> lentil curry/sambar, vegetables -> any vegetable dish.\n"
            "- unexpected_items: foods on the plate that are NOT part of the plan. kind=substitute when it "
            "seems to replace a planned component, otherwise extra.\n\n"
            "Do not assume the planned items are there because they are planned. If you cannot see "
            "something, say missing or unclear.\n"
        )
    else:
        p += "There is no planned menu to compare: return expected_check and unexpected_items as empty lists.\n"
    p += "Use notes (max two short sentences) for anything a reviewer should double-check. Never invent items."
    return p


def _pick_provider() -> str:
    explicit = (os.getenv("MEAL_VISION_PROVIDER") or os.getenv("ATTENDANCE_PROVIDER") or "").strip().lower()
    if explicit in ("gemini", "anthropic"):
        return explicit
    if os.getenv("GEMINI_API_KEY") and not os.getenv("ANTHROPIC_API_KEY"):
        return "gemini"
    return "anthropic"


def _model_override() -> Optional[str]:
    return os.getenv("MEAL_VISION_MODEL") or os.getenv("ATTENDANCE_VISION_MODEL")


async def _call_anthropic(jpeg: bytes, prompt: str) -> dict:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(503, "Photo analysis is not configured (ANTHROPIC_API_KEY missing).")
    try:
        from anthropic import AsyncAnthropic, APIError
    except ImportError:
        raise HTTPException(503, "Run: pip install anthropic")
    client = AsyncAnthropic(api_key=api_key)
    try:
        resp = await client.messages.create(
            model=_model_override() or DEFAULT_ANTHROPIC_MODEL, max_tokens=2000,
            tools=[_TOOL], tool_choice={"type": "tool", "name": "report_meal"},
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                             "data": base64.standard_b64encode(jpeg).decode()}},
                {"type": "text", "text": prompt}]}])
    except APIError as e:
        raise HTTPException(502, f"Vision service error: {getattr(e, 'message', str(e))}")
    data = next((b.input for b in resp.content if b.type == "tool_use"), None)
    if not data:
        raise HTTPException(502, "Vision service returned no result.")
    return data


async def _call_gemini(jpeg: bytes, prompt: str) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(503, "Photo analysis is not configured (GEMINI_API_KEY missing).")
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        raise HTTPException(503, "Run: pip install google-genai")
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=60_000))
    override = _model_override()
    models = [override] if override else DEFAULT_GEMINI_MODELS

    last = ""
    for model in models:
        for attempt in range(2):
            try:
                resp = await client.aio.models.generate_content(
                    model=model,
                    contents=[types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"), prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json", response_schema=MealPhotoResult,
                        temperature=0))
                try:
                    return json.loads(resp.text)
                except Exception:
                    last = "unreadable result"
                    break
            except Exception as e:
                log.exception("Gemini call failed (model=%s, attempt=%d)", model, attempt + 1)
                last = f"{type(e).__name__}: {e}"
                busy = any(t in last for t in ("503", "UNAVAILABLE", "500", "INTERNAL", "Timeout", "timed out",
                                               "ConnectError", "ReadError", "RemoteProtocolError", "Connection"))
                quota = "429" in last or "RESOURCE_EXHAUSTED" in last
                if busy and attempt == 0:
                    await asyncio.sleep(2)
                    continue
                if busy or quota or "404" in last or "NOT_FOUND" in last:
                    break
                raise HTTPException(502, f"Vision service error: {last[:200]}")
    if "429" in last or "RESOURCE_EXHAUSTED" in last:
        raise HTTPException(502, "Gemini free-tier limit reached. Wait a minute and try again.")
    raise HTTPException(502, f"Photo analysis is unavailable right now ({last[:120]}).")


def _clean(data: dict, component_names: List[str]) -> dict:
    """Defensive normalisation: the score code must never choke on odd model output."""
    items = []
    for it in data.get("items") or []:
        if isinstance(it, dict) and it.get("name"):
            items.append({**it, **{k: max(0.0, float(it[k])) for k in
                                   ("estimated_grams", "calories", "protein_g", "iron_mg", "calcium_mg")
                                   if isinstance(it.get(k), (int, float))}})
    return {
        "photo_type": data.get("photo_type", "unclear"),
        "image_quality": data.get("image_quality", "fair"),
        "items": items,
        "portion": data.get("portion", "adequate"),
        "expected_check": [c for c in data.get("expected_check") or [] if isinstance(c, dict)],
        "unexpected_items": [u for u in data.get("unexpected_items") or [] if isinstance(u, dict) and u.get("name")],
        "notes": str(data.get("notes") or ""),
    }


async def analyze_meal_photo(contents: bytes, meal_name: Optional[str], component_names: List[str]) -> dict:
    jpeg = _prepare_image(contents)
    prompt = build_prompt(meal_name, component_names)
    data = await (_call_gemini(jpeg, prompt) if _pick_provider() == "gemini" else _call_anthropic(jpeg, prompt))
    return _clean(data, component_names)
