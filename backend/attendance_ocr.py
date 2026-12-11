"""
Reads an attendance-register photo with a vision LLM and returns present / absent counts.

The result is only a suggestion: the frontend auto-fills the count fields and
the teacher confirms or corrects before saving.

Providers (set keys in backend/.env):
  GEMINI_API_KEY      Google Gemini (free tier available)
  ANTHROPIC_API_KEY   Anthropic Claude
Optional:
  ATTENDANCE_PROVIDER      "gemini" or "anthropic". If unset: Gemini when only
                           GEMINI_API_KEY is set, otherwise Anthropic.
  ATTENDANCE_VISION_MODEL  override the default model of the chosen provider
"""
import asyncio
import base64
import io
import json
import logging
import os
from typing import Literal, Optional

from fastapi import HTTPException
from PIL import Image, ImageOps
from pydantic import BaseModel

log = logging.getLogger("attendance_ocr")

DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5-5"
DEFAULT_GEMINI_MODELS = ["gemini-3.8-flash", "gemini-flash-latest", "gemini-3.6-flash", "gemini-flash-lite-latest"]
MAX_LONG_EDGE = 2000          # px; enough to read handwriting, keeps payload small
API_IMAGE_LIMIT_BYTES = 5 * 1024 * 1024


class AttendanceResult(BaseModel):
    readable: bool
    total_students: Optional[int] = None
    present_count: Optional[int] = None
    absent_count: Optional[int] = None
    confidence: Literal["high", "medium", "low"]
    notes: str


_TOOL = {
    "name": "report_attendance",
    "description": "Report the attendance counts read from the register photo.",
    "input_schema": {
        "type": "object",
        "properties": {
            "readable": {"type": "boolean", "description": "False if the photo is not an attendance register or is too blurry/cropped to count."},
            "total_students": {"type": ["integer", "null"], "description": "Number of student rows in the register for this class."},
            "present_count": {"type": ["integer", "null"], "description": "Students marked present for the chosen date/column."},
            "absent_count": {"type": ["integer", "null"], "description": "Students marked absent for the chosen date/column."},
            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
            "notes": {"type": "string", "description": "One or two short sentences: which column was used, unmarked rows, anything the teacher should double-check."},
        },
        "required": ["readable", "present_count", "absent_count", "confidence", "notes"],
    },
}


def _prepare_image(contents: bytes) -> bytes:
    """Fix phone-photo rotation, downscale, re-encode as JPEG."""
    try:
        img = Image.open(io.BytesIO(contents))
        img = ImageOps.exif_transpose(img).convert("RGB")
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read the image file.")

    img.thumbnail((MAX_LONG_EDGE, MAX_LONG_EDGE))

    quality = 90
    while True:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        if buf.tell() <= API_IMAGE_LIMIT_BYTES or quality <= 50:
            return buf.getvalue()
        quality -= 10


def _build_prompt(date_str: str, class_grade: Optional[str]) -> str:
    return (
        "This is a photo of a school attendance register. "
        f"The app's selected class is {class_grade or 'unknown'} and the requested date is {date_str}. "
        "If the register shows a different class or month, trust the register and mention it in notes.\n\n"
        "Rules:\n"
        "- Registers are often a monthly grid: one row per student, one column per day. "
        "A row of letters pre-printed under the date headers (e.g. 'P' in every column) is a template, "
        "NOT attendance. Ignore it. A day column counts as filled only if the student rows have marks in it.\n"
        "- Use the column for the requested date if student rows are marked in it. The register may be from "
        "another month or year. If the requested date's column has no student marks, use the latest column "
        "where most students are marked, and state exactly which day/column you used in notes.\n"
        "- Marks like a tick, 'P' or a dot mean present; a cross, 'A' or '0' mean absent. "
        "Follow the register's own legend if one is visible.\n"
        "- A student with no mark in the chosen column is neither present nor absent: do not guess, "
        "and mention how many such rows there are in notes.\n"
        "- If the register has printed or written totals, compare them with your count and flag any mismatch.\n"
        "- Count row by row. If the image is not a register or is unreadable, set readable=false "
        "and leave the counts null. Never invent numbers."
    )


def _pick_provider() -> str:
    explicit = (os.getenv("ATTENDANCE_PROVIDER") or "").strip().lower()
    if explicit in ("gemini", "anthropic"):
        return explicit
    if os.getenv("GEMINI_API_KEY") and not os.getenv("ANTHROPIC_API_KEY"):
        return "gemini"
    return "anthropic"


async def _call_anthropic(jpeg: bytes, prompt: str) -> dict:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Automatic counting is not configured (ANTHROPIC_API_KEY missing). Enter counts manually.",
        )
    try:
        from anthropic import AsyncAnthropic, APIError
    except ImportError:
        raise HTTPException(status_code=503, detail="Run: pip install anthropic")

    client = AsyncAnthropic(api_key=api_key)
    try:
        resp = await client.messages.create(
            model=os.getenv("ATTENDANCE_VISION_MODEL", DEFAULT_ANTHROPIC_MODEL),
            max_tokens=600,
            tools=[_TOOL],
            tool_choice={"type": "tool", "name": "report_attendance"},
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                 "data": base64.standard_b64encode(jpeg).decode()}},
                    {"type": "text", "text": prompt},
                ],
            }],
        )
    except APIError as e:
        raise HTTPException(status_code=502, detail=f"Vision service error: {getattr(e, 'message', str(e))}")

    data = next((b.input for b in resp.content if b.type == "tool_use"), None)
    if not data:
        raise HTTPException(status_code=502, detail="Vision service returned no result.")
    return data


async def _call_gemini(jpeg: bytes, prompt: str) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(
            status_code=503,
            detail="Automatic counting is not configured (GEMINI_API_KEY missing). Enter counts manually.",
        )
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        raise HTTPException(status_code=503, detail="Run: pip install google-genai")

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=45_000),  # ms; fail fast instead of hanging
    )

    # Free-tier models are sometimes overloaded (503) or out of quota (429, per model).
    # Try each model in turn, retrying an overloaded one once after a short wait.
    override = os.getenv("ATTENDANCE_VISION_MODEL")
    models = [override] if override else DEFAULT_GEMINI_MODELS

    last_msg = ""
    for model in models:
        for attempt in range(2):
            try:
                resp = await client.aio.models.generate_content(
                    model=model,
                    contents=[types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"), prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=AttendanceResult,
                        temperature=0,
                    ),
                )
                try:
                    return json.loads(resp.text)
                except Exception:
                    last_msg = "unreadable result"
                    break  # try next model
            except Exception as e:
                log.exception("Gemini call failed (model=%s, attempt=%d)", model, attempt + 1)
                last_msg = f"{type(e).__name__}: {e}"
                busy = any(t in last_msg for t in (
                    "503", "UNAVAILABLE", "500", "INTERNAL", "Timeout", "timed out",
                    "ConnectError", "ReadError", "RemoteProtocolError", "Connection",
                ))
                quota = "429" in last_msg or "RESOURCE_EXHAUSTED" in last_msg
                if busy and attempt == 0:
                    await asyncio.sleep(2)
                    continue
                if busy or quota or "404" in last_msg or "NOT_FOUND" in last_msg:
                    break  # try next model
                raise HTTPException(status_code=502, detail=f"Vision service error: {last_msg[:200]}")

    if "NOT_FOUND" in last_msg or "404" in last_msg:
        detail = "No Gemini model available for this key. Set ATTENDANCE_VISION_MODEL in backend/.env to a current Flash model from aistudio.google.com."
    elif "429" in last_msg or "RESOURCE_EXHAUSTED" in last_msg:
        detail = "Gemini free-tier limit reached. Wait a minute and click 'Read again', or enter counts manually."
    else:
        detail = f"Gemini didn't respond ({last_msg[:120]}). Check your internet connection, click 'Read again', or enter counts manually."
    raise HTTPException(status_code=502, detail=detail)


async def extract_attendance_counts(
    contents: bytes,
    date_str: str,
    class_grade: Optional[str] = None,
) -> dict:
    jpeg = _prepare_image(contents)
    prompt = _build_prompt(date_str, class_grade)

    provider = _pick_provider()
    data = await (_call_gemini(jpeg, prompt) if provider == "gemini" else _call_anthropic(jpeg, prompt))

    present = data.get("present_count")
    absent = data.get("absent_count")
    total = data.get("total_students")
    notes = data.get("notes", "")
    confidence = data.get("confidence", "low")

    # Sanity check: counts must be non-negative and not exceed the register size.
    if any(isinstance(v, int) and v < 0 for v in (present, absent, total)):
        present = absent = None
        confidence = "low"
    if (
        isinstance(present, int) and isinstance(absent, int) and isinstance(total, int)
        and present + absent > total
    ):
        confidence = "low"
        notes = (notes + " Present + absent exceeds the number of students; please recount.").strip()

    return {
        "readable": bool(data.get("readable", True)) and present is not None,
        "present_count": present,
        "absent_count": absent,
        "total_students": total,
        "confidence": confidence,
        "notes": notes,
    }
