"""Single gateway for every AI call in the system.

AI engines (AI_MODE in .env, or Admin -> Settings -> AI engine):
* "gemini" - Google Gemini API (needs internet + key). When Google is busy or the free quota is used up,
             the local Ollama model is used automatically (OLLAMA_FALLBACK=true).
* "ollama" - a free local model on this computer through Ollama (no internet, no limits, private).
* "mock"   - built-in offline logic for demos.

* Every function asks the model for strict JSON and validates it with Pydantic.
* On invalid output it retries once, then raises AIServiceError with a friendly message.
* AI_MODE=mock in .env switches to built-in offline logic so the system can still be
  demonstrated without internet. Mock output is clearly labelled.
* Only the minimum data is sent: no passwords, no student names, no other subjects.
"""
from __future__ import annotations

import contextvars
import json
import logging
import os
import random
import re
import zlib
from contextlib import contextmanager
from typing import Optional

import numpy as np
from pydantic import BaseModel, Field, ValidationError, field_validator

from ..config import settings
from . import prompts

log = logging.getLogger("ai")

BLOOMS = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"]
DIFFS = ["Easy", "Medium", "Hard"]


class AIServiceError(Exception):
    """Raised when the AI service cannot return a usable answer."""


# --------------------------------------------------------------------------- schemas
def _int_like(v):
    """Accept 11, "11", "Q11", "Unit 2", "2 marks" -> int (models differ in how they write numbers)."""
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return int(v)
    m = re.search(r"-?\d+", str(v))
    return int(m.group()) if m else None


def _float_like(v):
    if isinstance(v, (int, float)) or v is None:
        return v
    m = re.search(r"-?\d+(\.\d+)?", str(v))
    return float(m.group()) if m else 0.0


class GeneratedQuestion(BaseModel):
    text: str
    type: str
    marks: int
    unit_no: Optional[int] = None
    topic: Optional[str] = None
    difficulty: str = "Medium"
    bloom_level: str = "Understand"
    co_code: Optional[str] = None
    options: Optional[list[str]] = None
    correct_option: Optional[int] = None

    _ints = field_validator("marks", "unit_no", "correct_option", mode="before")(classmethod(
        lambda cls, v: _int_like(v)))


class GeneratedQuestionList(BaseModel):
    questions: list[GeneratedQuestion]


class MarkingPoint(BaseModel):
    point: str
    marks: float

    _num = field_validator("marks", mode="before")(classmethod(lambda cls, v: _float_like(v)))


class AnswerKeyOut(BaseModel):
    model_answer: str
    marking_points: list[MarkingPoint]


class ClassificationOut(BaseModel):
    bloom_level: str
    difficulty: str
    reason: str = ""


class EvalPoint(BaseModel):
    point: str
    awarded: float
    max: float
    reason: str = ""

    _nums = field_validator("awarded", "max", mode="before")(classmethod(lambda cls, v: _float_like(v)))


class EvaluationOut(BaseModel):
    points: list[EvalPoint]
    total: float
    feedback: str = ""


class SearchFilters(BaseModel):
    intent: Optional[str] = "questions"
    subject: Optional[str] = None
    unit_no: Optional[int] = None
    topic: Optional[str] = None
    co_code: Optional[str] = None
    difficulty: Optional[str] = None
    bloom_level: Optional[str] = None
    question_type: Optional[str] = None
    year: Optional[int] = None
    keyword: Optional[str] = None


class Summary(BaseModel):
    summary: str


class ChatReply(BaseModel):
    reply: str


class ExtractedUnit(BaseModel):
    unit_no: int
    title: str
    topics: list[str] = Field(default_factory=list)


class ExtractedUnits(BaseModel):
    units: list[ExtractedUnit]


# --------------------------------------------------------------------------- helpers
def _normalise_choice(value: str | None, allowed: list[str], default: str) -> str:
    if not value:
        return default
    for a in allowed:
        if value.strip().lower().startswith(a.lower()[:5]):
            return a
    return default


# Per-request engine choice (the assistant's Gemini / Ollama switch) and which engine really answered.
_ENGINE: contextvars.ContextVar[str | None] = contextvars.ContextVar("ai_engine", default=None)
_ANSWERED_BY: contextvars.ContextVar[str | None] = contextvars.ContextVar("ai_answered_by", default=None)


@contextmanager
def engine_override(engine: str | None):
    """Use `engine` ("gemini" / "ollama") for the AI calls inside this block only."""
    token = _ENGINE.set(engine if engine in ("gemini", "ollama") else None)
    _ANSWERED_BY.set(None)
    try:
        yield
    finally:
        _ENGINE.reset(token)


def answered_by() -> str | None:
    return _ANSWERED_BY.get()


def _mode() -> str:
    return _ENGINE.get() or settings.AI_MODE


def is_mock() -> bool:
    return _mode() == "mock"


def is_ollama() -> bool:
    return _mode() == "ollama"


def is_hosted() -> bool:
    """True on the online server (Render): Ollama is reached on the user's Mac through the relay tunnel."""
    return bool(os.getenv("RENDER") or os.getenv("FRONTEND_DIST"))


_remote_cache: dict = {"at": 0.0, "val": None}


def remote_ollama(max_age_seconds: int = 150) -> dict | None:
    """The Mac's relay (address + key) if it sent a heartbeat recently, else None. Cached for 15 s."""
    import time
    from datetime import datetime, timezone
    if time.monotonic() - _remote_cache["at"] < 15:
        return _remote_cache["val"]
    val = None
    try:
        from ..odm import database
        doc = database()["remote_ollama"].find_one({"_id": "mac"})
        if doc and doc.get("url") and doc.get("key") and doc.get("updated_at"):
            age = (datetime.now(timezone.utc).replace(tzinfo=None) - doc["updated_at"]).total_seconds()
            if age <= max_age_seconds:
                val = {"url": doc["url"].rstrip("/"), "key": doc["key"], "model": doc.get("model")}
    except Exception as exc:  # noqa: BLE001
        log.warning("Could not read the Mac relay address: %s", str(exc)[:160])
    _remote_cache.update(at=time.monotonic(), val=val)
    return val


def _ollama_target() -> tuple[str, dict, str, float]:
    """(base url, headers, model, timeout) of the Ollama to use: this computer, or the user's Mac via the relay."""
    if is_hosted():
        r = remote_ollama()
        if not r:
            raise AIServiceError("Your Mac is offline (start 'Start Exam App' on the Mac to use Ollama).")
        # Cloudflare quick tunnels end requests after 100 s
        return r["url"], {"x-relay-key": r["key"]}, r.get("model") or settings.OLLAMA_MODEL, 95.0
    return settings.OLLAMA_URL, {}, settings.OLLAMA_MODEL, float(settings.OLLAMA_TIMEOUT_SECONDS)


# =========================================================================== Ollama (local AI)
def ollama_status() -> dict:
    """Is the local Ollama server running and which models are installed?"""
    import httpx
    try:
        base, headers, _model, _t = _ollama_target()
        r = httpx.get(f"{base}/api/tags", headers=headers, timeout=3 if not headers else 8)
        r.raise_for_status()
        names = [m.get("name", "") for m in r.json().get("models", [])]
        want = settings.OLLAMA_MODEL if ":" in settings.OLLAMA_MODEL else settings.OLLAMA_MODEL + ":latest"
        return {"running": True, "models": names, "model": settings.OLLAMA_MODEL, "model_ready": want in names,
                "embed_model": _ollama_embed_model(names), "vision_model": settings.OLLAMA_VISION_MODEL or None}
    except Exception:  # noqa: BLE001
        return {"running": False, "models": [], "model": settings.OLLAMA_MODEL, "model_ready": False,
                "embed_model": None, "vision_model": settings.OLLAMA_VISION_MODEL or None}


def _ollama_embed_model(installed: list[str] | None = None) -> str | None:
    want = (settings.OLLAMA_EMBED_MODEL or "").strip()
    if not want:
        return None
    if installed is None:
        return want
    full = want if ":" in want else want + ":latest"
    return want if full in installed else None


def _split_parts(prompt) -> tuple[str, list[bytes]]:
    """Text + images from a Gemini-style prompt (str, or list of str / image parts)."""
    if isinstance(prompt, str):
        return prompt, []
    texts, images = [], []
    for p in prompt:
        if isinstance(p, str):
            texts.append(p)
        else:
            data = getattr(getattr(p, "inline_data", None), "data", None)
            if data:
                images.append(data)
    return "\n".join(texts), images


def _ollama_json(prompt, schema: type[BaseModel], temperature: float = 0.4,
                 system: str | None = prompts.SYSTEM_EXAMINER) -> BaseModel:
    """Ask the local Ollama model for JSON that matches `schema` (structured output), validated by Pydantic."""
    import base64

    import httpx

    text, images = _split_parts(prompt)
    base, headers, model, timeout = _ollama_target()
    if images:
        if not settings.OLLAMA_VISION_MODEL:
            raise AIServiceError("Reading photos with the local AI needs a vision model. Run "
                                 "`ollama pull qwen2.5vl:3b` and set OLLAMA_VISION_MODEL=qwen2.5vl:3b in backend/.env, "
                                 "or use Gemini for answer sheets.")
        model = settings.OLLAMA_VISION_MODEL
    shape = json.dumps(schema.model_json_schema())
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    user_msg = {"role": "user", "content": text + "\n\nReply with ONE JSON object only (no markdown) that "
                                                   "matches this JSON schema:\n" + shape}
    if images:
        user_msg["images"] = [base64.b64encode(b).decode() for b in images]
    messages.append(user_msg)
    last_error = None
    for attempt, fmt in enumerate((schema.model_json_schema(), "json")):
        body = {"model": model, "stream": False, "format": fmt, "messages": messages,
                "options": {"temperature": temperature, "num_ctx": 8192}, "keep_alive": "30m"}
        try:
            r = httpx.post(f"{base}/api/chat", json=body, headers=headers, timeout=timeout)
        except httpx.ConnectError as exc:
            raise AIServiceError("The local AI (Ollama) is not running. Open the Ollama app, "
                                 "or switch the AI engine to Gemini in Settings.") from exc
        except httpx.TimeoutException as exc:
            raise AIServiceError("The local AI took too long. Try fewer questions at a time.") from exc
        if r.status_code in (401, 502, 503, 530):  # relay key refused / tunnel or Mac gone
            raise AIServiceError("Your Mac's Ollama could not be reached right now.")
        if r.status_code == 404:
            raise AIServiceError(f"The local model '{model}' is not installed. Run: ollama pull {model}")
        if r.status_code >= 400:
            last_error = r.text[:200]
            continue
        raw = (r.json().get("message", {}).get("content") or "").strip()
        if raw.startswith("```"):
            raw = raw.strip("`").removeprefix("json").strip()
        try:
            if raw.startswith("[") and len(schema.model_fields) == 1:
                raw = json.dumps({next(iter(schema.model_fields)): json.loads(raw)})
            out = schema.model_validate_json(raw)
            log.info("Ollama %s via %s ok", schema.__name__, model)
            _ANSWERED_BY.set("ollama")
            return out
        except (ValidationError, json.JSONDecodeError, ValueError) as exc:
            last_error = exc
            log.warning("Ollama %s returned invalid JSON (attempt %s): %s", model, attempt + 1, str(exc)[:200])
    raise AIServiceError(f"The local AI did not return a valid answer. Please try again. ({str(last_error)[:150]})")


def _ollama_available() -> bool:
    return settings.OLLAMA_FALLBACK and ollama_status()["model_ready"]


_client = None


def _get_client():
    global _client
    if _client is None:
        if not settings.GEMINI_API_KEY:
            raise AIServiceError("Gemini API key is not configured. Add GEMINI_API_KEY to backend/.env "
                                 "or set AI_MODE=mock for offline demo mode.")
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:  # pragma: no cover
            raise AIServiceError("The google-genai package is not installed (pip install google-genai).") from exc
        _client = genai.Client(
            api_key=settings.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=settings.GEMINI_TIMEOUT_SECONDS * 1000),
        )
    return _client


def _is_limit_or_busy(msg: str) -> bool:
    return any(x in msg for x in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE", "high demand", "overloaded"))


_discovered: list[str] | None = None


def _discover_models(client) -> list[str]:
    """Other text models this API key can use (asked once, cached). Used only when the
    configured models are out of quota or busy, so the app keeps working on the free tier."""
    global _discovered
    if _discovered is not None:
        return _discovered
    found = []
    try:
        for m in client.models.list():
            name = (m.name or "").removeprefix("models/")
            actions = getattr(m, "supported_actions", None) or []
            if "flash" in name and "generateContent" in actions and not any(
                    x in name for x in ("image", "tts", "audio", "live", "embedding", "preview", "omni", "thinking")):
                found.append(name)
    except Exception as exc:  # listing is a bonus; never fail because of it
        log.warning("Could not list Gemini models: %s", str(exc)[:200])
    # newest first
    _discovered = sorted(set(found), reverse=True)[:6]
    log.info("Extra Gemini models available: %s", _discovered)
    return _discovered


def _call_json(prompt, schema: type[BaseModel], temperature: float = 0.4,
               system: str | None = prompts.SYSTEM_EXAMINER, budget: float = 45.0) -> BaseModel:
    """Call Gemini in JSON mode and validate with Pydantic.

    * invalid JSON -> retried once on the same model
    * busy model (503) -> short wait and retry, then the next model
    * quota limit (429) -> the next backup model straight away
    * when every configured model fails, other flash models of the same key are tried
    """
    import time

    ollama_failed = False
    if is_ollama():
        try:
            return _ollama_json(prompt, schema, temperature, system)
        except AIServiceError as exc:
            # Ollama closed, too slow, or no vision model for photos: use Gemini as the backup
            if not settings.GEMINI_API_KEY:
                raise
            log.info("Ollama could not answer (%s) - using Gemini as backup", str(exc)[:160])
            ollama_failed = True
    try:
        from google.genai import types

        client = _get_client()
    except AIServiceError:
        if not ollama_failed and _ollama_available():  # no Gemini key: use the local model instead
            return _ollama_json(prompt, schema, temperature, system)
        raise
    configured = [settings.GEMINI_MODEL] + [m for m in settings.GEMINI_FALLBACK_MODELS if m != settings.GEMINI_MODEL]
    last_error = None
    tried: list[str] = []
    started = time.monotonic()
    # `budget` (seconds) keeps the web request from hanging when Google is overloaded.
    # `prompt` may be text or a list of parts (text + images for answer-sheet reading).

    def attempt_model(model: str, tries: int = 2):
        nonlocal last_error
        for attempt in range(tries):
            if time.monotonic() - started > budget:
                return None
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=prompt,
                    # JSON mode; the exact shape is described in the prompt and validated
                    # here with Pydantic (more tolerant than the API's strict schema mode).
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        response_mime_type="application/json",
                        temperature=temperature,
                    ),
                )
                usage = getattr(resp, "usage_metadata", None)
                if usage is not None:
                    log.info("Gemini %s via %s tokens: %s", schema.__name__, model,
                             getattr(usage, "total_token_count", "?"))
                raw = (resp.text or "").strip()
                if raw.startswith("```"):  # strip accidental markdown fences
                    raw = raw.strip("`").removeprefix("json").strip()
                if raw.startswith("[") and len(schema.model_fields) == 1:  # bare list -> {"field": [...]}
                    raw = json.dumps({next(iter(schema.model_fields)): json.loads(raw)})
                out = schema.model_validate_json(raw)
                _ANSWERED_BY.set("gemini")
                return out
            except (ValidationError, json.JSONDecodeError, ValueError) as exc:
                last_error = exc
                log.warning("Gemini %s returned invalid JSON (attempt %s): %s", model, attempt + 1, exc)
                if attempt >= 1:
                    return None
            except Exception as exc:  # network, quota, timeout, auth ...
                last_error = exc
                msg = str(exc)
                log.warning("Gemini %s call failed (attempt %s): %s", model, attempt + 1, msg[:300])
                if "API key" in msg or "PERMISSION_DENIED" in msg or "401" in msg:
                    raise AIServiceError("Gemini rejected the API key. Check GEMINI_API_KEY in backend/.env.")
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "404" in msg or "NOT_FOUND" in msg:
                    return None  # this model is used up / unavailable -> next model
                if _is_limit_or_busy(msg) and attempt < tries - 1:
                    time.sleep(2)  # busy: wait a moment and retry
                    continue
                return None
        return None

    for model in configured:
        tried.append(model)
        out = attempt_model(model)
        if out is not None:
            return out
    for model in _discover_models(client):
        if model in tried or time.monotonic() - started > budget:
            continue
        tried.append(model)
        out = attempt_model(model, tries=1)
        if out is not None:
            return out
    msg = str(last_error)
    if not ollama_failed and _ollama_available():  # Google busy / out of quota: keep working with the local model
        log.info("Gemini unavailable (%s) - using local Ollama model %s", msg[:120], settings.OLLAMA_MODEL)
        try:
            return _ollama_json(prompt, schema, temperature, system)
        except AIServiceError as exc:
            log.warning("Ollama fallback failed too: %s", exc)
    if _is_limit_or_busy(msg):
        raise AIServiceError("Google's free AI is busy or today's free quota is used up. "
                             "Please try again in a few minutes (daily limits reset after 24 hours).")
    raise AIServiceError("The AI service did not return a valid answer. Please try again. "
                         f"(Details: {msg[:200]})")


def _fmt_syllabus(units: list[dict]) -> str:
    lines = []
    for u in units:
        topics = "; ".join(u.get("topics", [])) or "(all topics of this unit)"
        lines.append(f"Unit {u['unit_no']}: {u['title']} -- Topics: {topics}")
    return "\n".join(lines)


# =========================================================================== M4
def generate_questions(*, subject_code: str, subject_name: str, units: list[dict], cos: list[dict],
                       qtype: str, marks: int, count: int, difficulty_targets: dict[str, int],
                       avoid: list[str], unit_plan: list[int] | None = None) -> list[GeneratedQuestion]:
    """units: [{"unit_no", "title", "topics": [...]}], cos: [{"co_code", "description"}]
    unit_plan: optional unit number for each question (guarantees syllabus coverage)."""
    if count <= 0:
        return []
    if is_mock():
        if unit_plan:
            by_no = {u["unit_no"]: u for u in units}
            out = []
            for i, no in enumerate(unit_plan[:count]):
                one = _mock_generate([by_no.get(no, units[0])], cos, qtype, marks, 1,
                                     {list(difficulty_targets)[i % max(1, len(difficulty_targets))]: 1}
                                     if difficulty_targets else {"Medium": 1})
                out.extend(one)
            return out
        return _mock_generate(units, cos, qtype, marks, count, difficulty_targets)
    plan_txt = ""
    if unit_plan:
        plan_txt = ("- UNIT PLAN (mandatory): " + ", ".join(f"question {i + 1} from Unit {u}"
                                                          for i, u in enumerate(unit_plan[:count]))
                    + ". Each question must really be about a topic of its planned unit, and use the CO of that unit.")

    prompt = prompts.GENERATE_QUESTIONS.format(
        count=count, subject_code=subject_code, subject_name=subject_name,
        syllabus=_fmt_syllabus(units),
        cos="\n".join(f"{c['co_code']}: {c['description']}" for c in cos),
        qtype=qtype, qtype_desc=prompts.QTYPE_DESCRIPTIONS.get(qtype, qtype), marks=marks,
        difficulty_targets=", ".join(f"{k}: {v}" for k, v in difficulty_targets.items() if v) or "any",
        mcq_rules=prompts.MCQ_RULES if qtype == "mcq" else prompts.NON_MCQ_RULES,
        avoid="\n".join(f"  * {t[:160]}" for t in avoid[:60]) or "  (none)",
    )
    if plan_txt:
        prompt = prompt.replace("- Spread the questions across different units/topics where possible.", plan_txt)
    result: GeneratedQuestionList = _call_json(prompt, GeneratedQuestionList, temperature=0.8)
    cleaned = []
    valid_cos = {c["co_code"] for c in cos}
    valid_units = {u["unit_no"] for u in units}
    for i, q in enumerate(result.questions[:count]):
        q.type = qtype
        q.marks = marks
        q.difficulty = _normalise_choice(q.difficulty, DIFFS, "Medium")
        q.bloom_level = _normalise_choice(q.bloom_level, BLOOMS, "Understand")
        if unit_plan and i < len(unit_plan) and q.unit_no not in valid_units:
            q.unit_no = unit_plan[i]  # small local models sometimes forget the unit
        if q.co_code and q.co_code.upper().replace(" ", "") in valid_cos:
            q.co_code = q.co_code.upper().replace(" ", "")
        if q.co_code not in valid_cos:
            # usual syllabus layout: Unit n -> COn (faculty can still change it before approving)
            guess = f"CO{q.unit_no}" if q.unit_no else None
            q.co_code = guess if guess in valid_cos else (next(iter(valid_cos)) if len(valid_cos) == 1 else None)
        if qtype == "mcq":
            if not q.options or len(q.options) < 2 or q.correct_option is None \
                    or not (0 <= q.correct_option < len(q.options)):
                continue  # discard broken MCQ
        else:
            q.options, q.correct_option = None, None
        if q.text.strip():
            cleaned.append(q)
    if not cleaned:
        raise AIServiceError("The AI did not return any usable questions. Please try again.")
    return cleaned


# =========================================================================== M7
def generate_answer_key(*, subject_name: str, question: str, qtype: str, marks: int,
                        options: list[str] | None, correct_option: int | None) -> AnswerKeyOut:
    if is_mock():
        return _mock_answer_key(question, qtype, marks, options, correct_option)
    options_block = ""
    if options:
        options_block = "OPTIONS:\n" + "\n".join(f"{i}. {o}" for i, o in enumerate(options))
        if correct_option is not None:
            options_block += f"\nCORRECT OPTION INDEX: {correct_option}"
    prompt = prompts.ANSWER_KEY.format(subject_name=subject_name, marks=marks, qtype=qtype,
                                       question=question, options_block=options_block)
    out: AnswerKeyOut = _call_json(prompt, AnswerKeyOut, temperature=0.3)
    return rebalance_points(out, marks)


class NumberedKey(BaseModel):
    question_no: int
    model_answer: str
    marking_points: list[MarkingPoint]

    _qno = field_validator("question_no", mode="before")(classmethod(lambda cls, v: _int_like(v)))


class NumberedKeys(BaseModel):
    keys: list[NumberedKey]


def generate_answer_keys_batch(subject_name: str, questions: list[dict]) -> dict[int, AnswerKeyOut]:
    """Draft answer keys for several questions in ONE AI call (saves free-tier quota).
    questions: [{"no", "text", "type", "marks"}] -> {no: AnswerKeyOut}"""
    if not questions:
        return {}
    if is_mock():
        return {q["no"]: _mock_answer_key(q["text"], q["type"], q["marks"], None, None) for q in questions}
    listing = "\n".join(f"Q{q['no']} ({q['marks']} marks, {q['type']}): {q['text']}" for q in questions)
    prompt = prompts.ANSWER_KEYS_BATCH.format(subject_name=subject_name, questions=listing)
    out: NumberedKeys = _call_json(prompt, NumberedKeys, temperature=0.3)
    marks = {q["no"]: q["marks"] for q in questions}
    result = {}
    for k in out.keys:
        if k.question_no in marks:
            result[k.question_no] = rebalance_points(
                AnswerKeyOut(model_answer=k.model_answer, marking_points=k.marking_points), marks[k.question_no])
    return result


def rebalance_points(out: AnswerKeyOut, marks: int) -> AnswerKeyOut:
    """Make sure the marking points add up exactly to the question's marks."""
    pts = [p for p in out.marking_points if p.point.strip()]
    if not pts:
        pts = [MarkingPoint(point="Correct and complete answer", marks=marks)]
    total = sum(p.marks for p in pts)
    if abs(total - marks) > 1e-6:
        if total <= 0:
            for p in pts:
                p.marks = marks / len(pts)
        else:
            for p in pts:
                p.marks = p.marks * marks / total
        # round to halves and fix the remainder on the last point
        for p in pts:
            p.marks = round(p.marks * 2) / 2
        diff = marks - sum(p.marks for p in pts)
        pts[-1].marks = max(0.5, pts[-1].marks + diff)
    out.marking_points = pts
    return out


# =========================================================================== M15
def classify_question(question: str, marks: int) -> ClassificationOut:
    if is_mock():
        return _mock_classify(question, marks)
    out: ClassificationOut = _call_json(prompts.CLASSIFY.format(question=question, marks=marks),
                                        ClassificationOut, temperature=0.1)
    out.bloom_level = _normalise_choice(out.bloom_level, BLOOMS, "Understand")
    out.difficulty = _normalise_choice(out.difficulty, DIFFS, "Medium")
    return out


# =========================================================================== M11
def evaluate_answer(*, question: str, model_answer: str, marking_points: list[dict],
                    student_answer: str, max_marks: float) -> EvaluationOut:
    if not student_answer or not student_answer.strip():
        return EvaluationOut(points=[EvalPoint(point=p["point"], awarded=0, max=p["marks"],
                                               reason="No answer written") for p in marking_points],
                             total=0, feedback="No answer was submitted.")
    if is_mock():
        out = _mock_evaluate(marking_points, student_answer)
    else:
        prompt = prompts.EVALUATE.format(
            question=question, max_marks=max_marks, model_answer=model_answer,
            marking_points="\n".join(f"- {p['point']} : {p['marks']}" for p in marking_points),
            student_answer=student_answer[:6000],
        )
        out = _call_json(prompt, EvaluationOut, temperature=0.0, system=None)
    # Clamp every point and the total so AI can never exceed the allowed marks
    for p in out.points:
        p.max = max(0.0, p.max)
        p.awarded = min(max(0.0, round(p.awarded * 2) / 2), p.max)
    out.total = min(sum(p.awarded for p in out.points), float(max_marks))
    return out


# =========================================================================== M20
_EXPLICIT_SEARCH = re.compile(r"\b(find|show|list|search|fetch|display|question bank|previous (year )?papers?|"
                              r"old papers?|syllabus topics?|topics of)\b")


def parse_search_query(message: str, subjects: list[dict], history: list[dict] | None = None) -> SearchFilters:
    """Chat or search? Decided instantly on the server when it is clear; the AI is asked only for unclear
    requests (saves one AI round trip, 2-6 s, on most messages)."""
    local = _mock_parse(message, subjects)
    if is_mock() or local.intent == "chat":
        return local
    if _EXPLICIT_SEARCH.search(message.lower()):
        return local  # "show hard questions from unit 3", "previous papers", "syllabus topics of unit 2" ...
    recent = "\n".join(f"{'USER' if h.get('role') == 'user' else 'ASSISTANT'}: {str(h.get('text', ''))[:300]}"
                       for h in (history or [])[-4:]) or "(none)"
    prompt = prompts.PARSE_SEARCH.format(
        recent=recent, message=message[:500],
        subjects=", ".join(f"{s['code']} - {s['name']}" for s in subjects) or "(none)")
    try:
        return _call_json(prompt, SearchFilters, temperature=0.0, system=None)
    except AIServiceError:
        return _mock_parse(message, subjects)  # graceful fallback for search


def summarise_results(message: str, result_lines: list[str]) -> str:
    if not result_lines:
        return "No matching results were found."
    if is_mock():
        return f"Found {len(result_lines)} matching result(s) for your request."
    try:
        out: Summary = _call_json(prompts.SUMMARISE_RESULTS.format(
            message=message[:300], results="\n".join(result_lines[:15])), Summary, system=None)
        return out.summary
    except AIServiceError:
        return f"Found {len(result_lines)} matching result(s)."


ROLE_RULES = {
    "student": "This user is a STUDENT: help them learn and prepare. Never reveal or guess questions of upcoming or "
               "unreleased exams; only released papers appear in search results.",
    "faculty": "This user is FACULTY: you may help with setting questions, answer keys, rubrics and CO-PO mapping.",
    "reviewer": "This user is the HOD / reviewer: help with reviewing papers, quality, CO-PO coverage and reports.",
    "admin": "This user is the ADMIN: help with setup, users, settings and reports.",
}


def chat_reply(message: str, history: list[dict], result_lines: list[str] | None, role: str, name: str) -> str:
    """A real conversational answer (Gemini, or the local model). `result_lines` are search results the
    user is already allowed to see (None = plain conversation, no search was made)."""
    first = (name or "").split(" ")[0] or "there"
    if is_mock():
        return _mock_chat(message, result_lines, first)
    system, prompt = _chat_prompt(message, history, result_lines, role, name, prompts.CHAT_TURN)
    try:
        out: ChatReply = _call_json(prompt, ChatReply, temperature=0.6, system=system, budget=40)
        return out.reply.strip() or _mock_chat(message, result_lines, first)
    except AIServiceError as exc:
        return f"Sorry, I could not reach the AI right now. {exc}"


def _chat_prompt(message: str, history: list[dict], result_lines: list[str] | None, role: str, name: str,
                 template: str) -> tuple[str, str]:
    hist = "\n".join(f"{'USER' if h.get('role') == 'user' else 'ASSISTANT'}: {str(h.get('text', ''))[:600]}"
                     for h in (history or [])[-8:]) or "(new conversation)"
    context = ""
    if result_lines is not None:
        context = ("SEARCH RESULTS from the college database (" + str(len(result_lines)) + " found):\n"
                   + ("\n".join(f"- {r[:300]}" for r in result_lines[:15]) or "(none)") + "\n\n")
    system = prompts.CHAT_SYSTEM.format(role=role, name=name or "user",
                                        role_rule=ROLE_RULES.get(role, ROLE_RULES["student"]))
    return system, template.format(history=hist, context=context, message=message[:2000])


def _ollama_stream(system: str, prompt: str):
    """Yields the local model's answer piece by piece (this computer, or the user's Mac via the relay)."""
    import httpx
    base, headers, model, timeout = _ollama_target()
    body = {"model": model, "stream": True, "keep_alive": "30m", "options": {"temperature": 0.6, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    try:
        with httpx.stream("POST", f"{base}/api/chat", json=body, headers=headers, timeout=timeout) as r:
            if r.status_code >= 400:
                raise AIServiceError(f"Ollama could not answer (HTTP {r.status_code}).")
            for line in r.iter_lines():
                if not line.strip():
                    continue
                part = json.loads(line)
                if part.get("message", {}).get("content"):
                    yield part["message"]["content"]
                if part.get("done"):
                    return
    except httpx.HTTPError as exc:
        raise AIServiceError(f"Ollama could not be reached ({type(exc).__name__}).") from exc


def chat_stream(message: str, history: list[dict], result_lines: list[str] | None, role: str, name: str,
                engine: str | None = None, info: dict | None = None):
    """Like chat_reply, but yields the answer piece by piece so the app can show it while it is written.
    `engine` = "gemini" / "ollama" (the assistant switch) or None for the app's setting. info["engine"] tells
    which engine really answered. Ollama falls back to Gemini when it cannot be reached, and back again."""
    info = info if info is not None else {}
    mode = engine if engine in ("gemini", "ollama") else settings.AI_MODE
    first = (name or "").split(" ")[0] or "there"
    if mode == "mock":
        yield _mock_chat(message, result_lines, first)
        return
    system, prompt = _chat_prompt(message, history, result_lines, role, name, prompts.CHAT_TURN_TEXT)
    if mode == "ollama":
        got = False
        try:
            for piece in _ollama_stream(system, prompt):
                got = True
                yield piece
            if got:
                info["engine"] = "ollama"
                return
        except (AIServiceError, ValueError) as exc:
            if got:
                return  # part of the answer is already on screen
            log.info("Ollama could not answer the chat (%s) - using Gemini", str(exc)[:120])
            if not settings.GEMINI_API_KEY:
                yield f"Sorry, the local AI is not available right now. {exc}"
                return
    try:
        from google.genai import types
        client = _get_client()
    except AIServiceError as exc:
        yield f"Sorry, I could not reach the AI right now. {exc}"
        return
    models = list(dict.fromkeys([settings.GEMINI_CHAT_MODEL, settings.GEMINI_MODEL, *settings.GEMINI_FALLBACK_MODELS]))
    last = None
    for model in models:
        got = False
        try:
            for chunk in client.models.generate_content_stream(
                    model=model, contents=prompt,
                    # 20 s per model: a model that hangs on the free tier must not block the chat
                    config=types.GenerateContentConfig(system_instruction=system, temperature=0.6,
                                                       http_options=types.HttpOptions(timeout=20000))):
                text = getattr(chunk, "text", None) or ""
                if text:
                    got = True
                    yield text
            if got:
                info["engine"] = "gemini"
                return
        except Exception as exc:  # noqa: BLE001 (quota, busy, network: try the next model)
            if got:
                return
            last = str(exc)
            log.warning("Gemini stream %s failed: %s", model, last[:200])
            if "API key" in last or "PERMISSION_DENIED" in last:
                yield "Sorry, Gemini rejected the API key. Please check GEMINI_API_KEY."
                return
    if mode != "ollama" and _ollama_available():  # Gemini busy: the local model, if it runs here
        try:
            got = False
            for piece in _ollama_stream(system, prompt):
                got = True
                yield piece
            if got:
                info["engine"] = "ollama"
                return
        except (AIServiceError, ValueError):
            pass
    yield ("Sorry, the AI is busy or today's free limit is used up. Please try again in a minute."
           if last and _is_limit_or_busy(last) else "Sorry, I could not reach the AI right now. Please try again.")


def _mock_chat(message: str, result_lines: list[str] | None, first: str) -> str:
    if result_lines is not None:
        return (f"I found {len(result_lines)} matching result(s)." if result_lines
                else "I could not find anything matching that. Try other words, a unit number or a CO.")
    return (f"Hi {first}! I'm the AI assistant of the AI Exam System. The app is in offline demo mode right now, "
            "so I can only search your exam data. Switch the AI engine to Gemini in Settings for full answers.")


# =========================================================================== M3
def extract_units_from_syllabus(text: str) -> ExtractedUnits:
    if is_mock():
        return _mock_extract_units(text)
    return _call_json(prompts.EXTRACT_UNITS.format(text=text[:15000]), ExtractedUnits,
                      temperature=0.1, system=None)


# =========================================================================== M16
LOCAL_EMBED_MODEL = "local-hash-1024"


def embedding_model_name() -> str:
    if is_mock():
        return LOCAL_EMBED_MODEL
    if is_ollama() or not settings.GEMINI_API_KEY:
        return f"ollama:{settings.OLLAMA_EMBED_MODEL}" if settings.OLLAMA_EMBED_MODEL else LOCAL_EMBED_MODEL
    return settings.GEMINI_EMBED_MODEL


def _ollama_embed(texts: list[str]) -> list[list[float]]:
    import httpx
    base, headers, _m, _t = _ollama_target()
    r = httpx.post(f"{base}/api/embed", headers=headers, json={"model": settings.OLLAMA_EMBED_MODEL, "input": texts},
                   timeout=settings.OLLAMA_TIMEOUT_SECONDS)
    r.raise_for_status()
    return r.json()["embeddings"]


def embed_texts(texts: list[str]) -> tuple[str, list[list[float]]]:
    """Return (model_name, vectors). Falls back to a local embedding if Gemini fails."""
    model = embedding_model_name()
    if model == LOCAL_EMBED_MODEL:
        return model, [local_embedding(t) for t in texts]
    if model.startswith("ollama:"):
        try:
            vectors = []
            for i in range(0, len(texts), 64):
                vectors.extend(_ollama_embed(texts[i:i + 64]))
            return model, vectors
        except Exception as exc:  # noqa: BLE001
            log.warning("Ollama embeddings failed, using local embeddings: %s", exc)
            return LOCAL_EMBED_MODEL, [local_embedding(t) for t in texts]
    try:
        from google.genai import types
        client = _get_client()
        vectors: list[list[float]] = []
        for i in range(0, len(texts), 50):  # batch to stay within API limits
            batch = texts[i:i + 50]
            res = client.models.embed_content(
                model=model, contents=batch,
                config=types.EmbedContentConfig(task_type="SEMANTIC_SIMILARITY", output_dimensionality=768))
            vectors.extend([list(e.values) for e in res.embeddings])
        return model, vectors
    except Exception as exc:
        log.warning("Embedding API failed, using local embeddings: %s", exc)
        return LOCAL_EMBED_MODEL, [local_embedding(t) for t in texts]


_STOP = set("""a an the of to in on for and or is are be what which how why with by from as at
explain define describe write give briefly short note notes about any two three four five its it this
that these those using use example examples marks mark following python program programs suitable various
different between difference differentiate distinguish compare brief detail detailed neat diagram simple
your you can do does will would should could""".split())


def _stem(word: str) -> str:
    """Very small suffix stripper so 'handling'/'handle' and 'types'/'type' match."""
    for suf in ("ations", "ation", "ings", "ing", "ies", "es", "ed", "ly", "s"):
        if len(word) > len(suf) + 2 and word.endswith(suf):
            return word[: -len(suf)] + ("y" if suf == "ies" else "")
    return word


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z0-9_]+", text.lower())
    return [_stem(w) for w in words if w not in _STOP]


def local_embedding(text: str, dims: int = 1024) -> list[float]:
    """Offline embedding used in mock mode: hashed stemmed words (strong),
    word bigrams (medium) and character trigrams (weak, for spelling variants)."""
    vec = np.zeros(dims, dtype=float)
    toks = _tokens(text)
    feats: list[tuple[str, float]] = [(w, 1.0) for w in toks]
    feats += [(f"{a}_{b}", 0.6) for a, b in zip(toks, toks[1:])]
    for w in toks:
        padded = f"#{w}#"
        feats += [(padded[i:i + 3], 0.12) for i in range(len(padded) - 2)]
    for f, weight in feats:
        data = f.encode("utf-8")
        vec[zlib.crc32(data) % dims] += weight           # two independent hashes per feature
        vec[zlib.adler32(data + b"#2") % dims] += weight  # make accidental collisions harmless
    norm = np.linalg.norm(vec)
    return (vec / norm).round(6).tolist() if norm else vec.tolist()


# =========================================================================== MOCK MODE
_MOCK_TEMPLATES = {
    "Easy": {"short": ["Define {t}.", "List any two features of {t}.", "What is meant by {t}?"],
             "long": ["Explain {t} in detail with an example."],
             "fill": ["______ is the term used for {t}."]},
    "Medium": {"short": ["Explain {t} with a simple example.", "Write short notes on {t}."],
               "long": ["Explain {t} with a suitable program/example and its output.",
                        "Describe the working of {t} with a neat diagram."]},
    "Hard": {"short": ["Differentiate {t} with a related concept.", "Analyse a common error related to {t}."],
             "long": ["Compare and analyse {t} with suitable examples and write a program to demonstrate it.",
                      "Design a solution that applies {t} to a real-world problem and explain each step."]},
}
_MOCK_BLOOM = {"Easy": "Remember", "Medium": "Understand", "Hard": "Analyze"}


def _mock_generate(units, cos, qtype, marks, count, targets) -> list[GeneratedQuestion]:
    rng = random.Random()
    pool = [(u["unit_no"], t) for u in units for t in (u.get("topics") or [u["title"]])]
    rng.shuffle(pool)
    diffs = [d for d, n in targets.items() for _ in range(n)] or ["Medium"] * count
    while len(diffs) < count:
        diffs.append("Medium")
    out = []
    for i in range(count):
        unit_no, topic = pool[i % len(pool)] if pool else (1, "the subject")
        diff = diffs[i]
        co = cos[(unit_no - 1) % len(cos)]["co_code"] if cos else None
        if qtype == "mcq":
            text = f"Which of the following statements about {topic} is correct?"
            options = [f"{topic} is used correctly as described in the syllabus",
                       f"{topic} cannot be used in Python programs",
                       f"{topic} is only available in hardware",
                       f"{topic} has no practical use"]
            out.append(GeneratedQuestion(text=f"[Mock AI] {text}", type="mcq", marks=marks, unit_no=unit_no,
                                         topic=topic, difficulty=diff, bloom_level=_MOCK_BLOOM[diff],
                                         co_code=co, options=options, correct_option=0))
            continue
        key = qtype if qtype in ("short", "long", "fill") else "short"
        templates = _MOCK_TEMPLATES[diff].get(key) or _MOCK_TEMPLATES["Medium"]["short"]
        text = rng.choice(templates).format(t=topic)
        out.append(GeneratedQuestion(text=f"[Mock AI] {text}", type=qtype, marks=marks, unit_no=unit_no,
                                     topic=topic, difficulty=diff, bloom_level=_MOCK_BLOOM[diff], co_code=co))
    return out


def _mock_answer_key(question, qtype, marks, options, correct_option) -> AnswerKeyOut:
    if qtype == "mcq" and options and correct_option is not None:
        return AnswerKeyOut(model_answer=f"Correct option: {options[correct_option]}",
                            marking_points=[MarkingPoint(point="Correct option selected", marks=marks)])
    labels = ["Definition / introduction", "Explanation of key concepts", "Example, program or diagram",
              "Conclusion / applications"]
    n = 1 if marks <= 1 else 2 if marks <= 3 else 3 if marks <= 6 else 4
    out = AnswerKeyOut(
        model_answer=f"[Mock AI draft] A complete answer to: {question}\nCover the definition, explanation, "
                     f"an example and the conclusion. Faculty should replace this draft with the real answer.",
        marking_points=[MarkingPoint(point=labels[i], marks=marks / n) for i in range(n)])
    return rebalance_points(out, marks)


_BLOOM_VERBS = [
    ("Create", ["design", "develop", "construct", "create", "formulate", "propose"]),
    ("Evaluate", ["evaluate", "justify", "assess", "judge", "critique", "recommend"]),
    ("Analyze", ["compare", "differentiate", "distinguish", "analyse", "analyze", "examine", "contrast"]),
    ("Apply", ["write a program", "write a python", "solve", "apply", "implement", "calculate", "demonstrate",
               "develop a program", "find the output", "illustrate"]),
    ("Understand", ["explain", "describe", "discuss", "summarise", "summarize", "classify", "why", "how"]),
    ("Remember", ["define", "list", "state", "name", "what is", "which", "identify", "recall", "expand", "______"]),
]


def _mock_classify(question: str, marks: int) -> ClassificationOut:
    q = question.lower()
    bloom, verb = "Understand", None
    for level, verbs in _BLOOM_VERBS:
        hit = next((v for v in verbs if v in q), None)
        if hit:
            bloom, verb = level, hit
            break
    rank = BLOOMS.index(bloom)
    diff = "Easy" if rank <= 1 and marks <= 2 else "Hard" if rank >= 3 or marks >= 10 else "Medium"
    reason = (f"The command word '{verb}' indicates the {bloom} level" if verb
              else "No clear command word; classified by question length and marks")
    return ClassificationOut(bloom_level=bloom, difficulty=diff, reason=f"[Rule-based] {reason}.")


def _mock_evaluate(marking_points: list[dict], answer: str) -> EvaluationOut:
    ans_tokens = set(_tokens(answer))
    points = []
    for p in marking_points:
        ptoks = set(_tokens(p["point"]))
        overlap = len(ptoks & ans_tokens) / max(1, len(ptoks))
        length_factor = min(1.0, len(ans_tokens) / 25)
        ratio = max(overlap, 0.6 * length_factor)
        awarded = round(ratio * float(p["marks"]) * 2) / 2
        points.append(EvalPoint(point=p["point"], awarded=awarded, max=float(p["marks"]),
                                reason=f"[Offline estimate] keyword match {overlap:.0%}, answer length considered"))
    return EvaluationOut(points=points, total=sum(x.awarded for x in points),
                         feedback="Offline estimate only. Faculty must verify.")


_SEARCH_WORDS = re.compile(r"\b(find|show|list|search|fetch|display|question bank|questions|papers?|syllabus|topics|"
                           r"unit\s*\d|co\s*\d|mcqs?)\b")


def _mock_parse(message: str, subjects: list[dict]) -> SearchFilters:
    m = message.lower()
    f = SearchFilters()
    if not _SEARCH_WORDS.search(m):
        f.intent = "chat"  # greeting / general question: answer it, do not search
        return f
    if any(w in m for w in ("paper", "previous year", "old question")):
        f.intent = "papers"
    elif any(w in m for w in ("syllabus", "topic", "topics")) and "question" not in m:
        f.intent = "syllabus"
    if (u := re.search(r"unit\s*(\d+|i{1,3}|iv|v)\b", m)):
        roman = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5}
        val = u.group(1)
        f.unit_no = int(val) if val.isdigit() else roman.get(val)
    if (c := re.search(r"\bco\s*(\d)", m)):
        f.co_code = f"CO{c.group(1)}"
    for d in DIFFS:
        if d.lower() in m:
            f.difficulty = d
    for b in BLOOMS:
        if b.lower() in m:
            f.bloom_level = b
    for t, words in {"mcq": ["mcq", "multiple choice", "objective"], "long": ["long", "essay", "descriptive"],
                     "short": ["short", "two mark", "2 mark"], "fill": ["fill"]}.items():
        if any(w in m for w in words):
            f.question_type = t
    if (y := re.search(r"\b(20\d\d)\b", m)):
        f.year = int(y.group(1))
    for s in subjects:
        if s["code"].lower() in m or s["name"].lower() in m:
            f.subject = s["code"]
    filler = set("show me find search get all questions question papers paper unit co on about from in the for "
                 "give list easy medium hard mcq short long please previous year syllabus topics topic of "
                 "and with marks mark".split())
    words = [w for w in re.findall(r"[a-z0-9]+", m) if w not in filler and not w.isdigit() and len(w) > 2]
    if f.subject:
        words = [w for w in words if w not in " ".join(
            s["name"].lower() + " " + s["code"].lower() for s in subjects)]
    f.keyword = " ".join(words[:5]) or None
    return f


def _mock_extract_units(text: str) -> ExtractedUnits:
    units: list[ExtractedUnit] = []
    roman = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6}
    pattern = re.compile(r"unit\s*[-:]?\s*([IVX]+|\d+)\s*[-:.]?\s*(.*)", re.IGNORECASE)
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.match(r"(text\s*books?|references?|reference books|list of (experiments|practicals)|practicals?)\b",
                    line, re.IGNORECASE):
            current = None  # stop adding topics after the units section
            continue
        m = pattern.match(line)
        if m:
            num = m.group(1).upper()
            no = int(num) if num.isdigit() else roman.get(num, len(units) + 1)
            current = ExtractedUnit(unit_no=no, title=m.group(2).strip(" -:") or f"Unit {no}", topics=[])
            units.append(current)
        elif current is not None and len(current.topics) < 15:
            parts = [p.strip(" .-") for p in re.split(r"[,;]", line) if p.strip(" .-")]
            current.topics.extend(p[:120] for p in parts if 2 < len(p) < 120)
    if not units:
        raise AIServiceError("Could not find 'UNIT' headings in the syllabus text (offline mode). "
                             "Add units manually or use AI_MODE=gemini.")
    return ExtractedUnits(units=units)


# =========================================================================== Student AI practice paper
class PracticeQ(BaseModel):
    no: int
    section: str = "A"
    type: str
    marks: int
    unit_no: Optional[int] = None
    topic: Optional[str] = None
    text: str
    options: Optional[list[str]] = None
    correct_option: Optional[int] = None
    hint: str = ""
    model_answer: str = ""
    marking_points: list[MarkingPoint] = []

    _ints = field_validator("no", "marks", "unit_no", "correct_option", mode="before")(classmethod(
        lambda cls, v: _int_like(v)))


class PracticeQList(BaseModel):
    questions: list[PracticeQ]


class PracticeEvalPoint(BaseModel):
    point: str = ""
    awarded: float = 0
    max: float = 0

    _nums = field_validator("awarded", "max", mode="before")(classmethod(lambda cls, v: _float_like(v)))


class PracticeEval(BaseModel):
    no: int
    awarded: float = 0
    feedback: str = ""
    points: list[PracticeEvalPoint] = []

    _n = field_validator("no", mode="before")(classmethod(lambda cls, v: _int_like(v)))
    _a = field_validator("awarded", mode="before")(classmethod(lambda cls, v: _float_like(v)))


class PracticeEvalList(BaseModel):
    results: list[PracticeEval]


def generate_practice_paper(*, subject_code: str, subject_name: str, units: list[dict], total_marks: int,
                            difficulty: str, sections: list[dict], unit_plan: list[int]) -> list[PracticeQ]:
    """sections: [{"name": "A", "type": "mcq", "count": 5, "marks": 1}]. One AI call for the whole paper
    (questions + model answers), which keeps the free quota usage low."""
    if is_mock():  # offline mode: the caller falls back to the question bank / syllabus topics
        raise AIServiceError("Offline mode (AI_MODE=mock)")
    sec_txt = "\n".join(
        f"- Section {s['name']}: {s['count']} x {prompts.QTYPE_DESCRIPTIONS.get(s['type'], s['type'])}, "
        f"{s['marks']} mark(s) each (type \"{s['type']}\")" for s in sections)
    plan_txt = ", ".join(f"Q{i + 1}: Unit {u}" for i, u in enumerate(unit_plan))
    prompt = prompts.PRACTICE_PAPER.format(subject_code=subject_code, subject_name=subject_name,
                                           total_marks=total_marks, difficulty=difficulty,
                                           syllabus=_fmt_syllabus(units), sections=sec_txt, unit_plan=plan_txt)
    out: PracticeQList = _call_json(prompt, PracticeQList, temperature=0.9)
    return out.questions


def evaluate_practice_batch(subject_name: str, items: list[dict]) -> dict[int, PracticeEval]:
    """items: [{"no", "text", "marks", "model_answer", "marking_points", "answer"}] -> {no: PracticeEval}"""
    if not items:
        return {}
    if is_mock():  # offline mode: the caller uses the local keyword check
        raise AIServiceError("Offline mode (AI_MODE=mock)")
    blocks = []
    for it in items:
        scheme = "; ".join(f"{p['point']} ({p['marks']})" for p in it["marking_points"])
        blocks.append(f"Q{it['no']} ({it['marks']} marks): {it['text']}\nMODEL ANSWER: {it['model_answer'][:1500]}\n"
                      f"MARKING SCHEME: {scheme}\nSTUDENT ANSWER: \"\"\"{(it['answer'] or '')[:3000]}\"\"\"")
    out: PracticeEvalList = _call_json(prompts.EVALUATE_PRACTICE.format(subject_name=subject_name,
                                                                        items="\n\n".join(blocks)),
                                       PracticeEvalList, temperature=0.0, system=None)
    return {r.no: r for r in out.results}


def local_practice_eval(answer: str, model_answer: str, marking_points: list[dict], marks: float) -> dict:
    """Offline marking used when the AI is busy: compares key words of the student's answer with the
    model answer and each marking point. Clearly labelled as an estimate."""
    ans = set(_tokens(answer or ""))
    if not ans:
        return {"awarded": 0.0, "feedback": "No answer written.", "points": [
            {"point": p["point"], "awarded": 0.0, "max": float(p["marks"])} for p in marking_points], "offline": True}
    model = set(_tokens(model_answer or ""))
    cover = len(ans & model) / max(1, min(len(model), 40))
    pts = []
    for p in marking_points:
        ptoks = set(_tokens(p["point"]))
        ratio = max(len(ptoks & ans) / max(1, len(ptoks)), min(1.0, cover * 1.3))
        pts.append({"point": p["point"], "max": float(p["marks"]),
                    "awarded": min(float(p["marks"]), round(ratio * float(p["marks"]) * 2) / 2)})
    total = min(float(marks), sum(p["awarded"] for p in pts))
    fb = ("Good coverage of the key ideas." if total >= 0.7 * marks else
          "Some key points are covered; compare with the model answer to see what is missing." if total > 0 else
          "Your answer does not match the key points yet. Study the model answer.")
    return {"awarded": total, "feedback": fb + " (Quick offline check – AI was busy.)", "points": pts,
            "offline": True}


# =========================================================================== Handwritten answer-sheet checking
class SheetPoint(BaseModel):
    point: str = ""
    awarded: float = 0
    max: float = 0

    _nums = field_validator("awarded", "max", mode="before")(classmethod(lambda cls, v: _float_like(v)))


class SheetResult(BaseModel):
    no: int
    answered: bool = True
    transcript: str = ""
    awarded: float = 0
    feedback: str = ""
    points: list[SheetPoint] = []

    _n = field_validator("no", mode="before")(classmethod(lambda cls, v: _int_like(v)))
    _a = field_validator("awarded", mode="before")(classmethod(lambda cls, v: _float_like(v)))


class SheetReading(BaseModel):
    results: list[SheetResult]
    legibility: str = "fair"
    notes: str = ""


def read_answer_sheet(subject_name: str, questions: list[dict], images: list[bytes]) -> SheetReading:
    """Gemini reads photos of a handwritten answer sheet, transcribes each answer and suggests marks
    against the answer key. The teacher always verifies (AI only suggests)."""
    if is_mock():
        raise AIServiceError("Reading handwriting needs a real AI model (Gemini, or a local Ollama vision model). "
                             "You can type the answers below and check them instead.")
    from google.genai import types

    blocks = []
    for q in questions:
        line = f"Q{q['no']} ({q['marks']} marks, {q['type']}): {q['text']}"
        if q.get("options"):
            line += "\n  OPTIONS: " + "  ".join(f"({'abcd'[i]}) {o}" for i, o in enumerate(q["options"]))
            if q.get("correct_option") is not None:
                line += f"\n  CORRECT OPTION: ({'abcd'[q['correct_option']]})"
        line += f"\n  MODEL ANSWER: {(q.get('model_answer') or '')[:1200]}"
        line += "\n  MARKING SCHEME: " + "; ".join(f"{p['point']} ({p['marks']})" for p in q["marking_points"])
        blocks.append(line)
    prompt = prompts.READ_ANSWER_SHEET.format(subject_name=subject_name, pages=len(images),
                                              questions="\n\n".join(blocks))
    parts = [prompt] + [types.Part.from_bytes(data=b, mime_type="image/jpeg") for b in images]
    out: SheetReading = _call_json(parts, SheetReading, temperature=0.0, system=None, budget=100.0)
    return out


# =========================================================================== Previous-paper import
class ImportedQuestion(BaseModel):
    text: str
    type: str = "short"
    marks: Optional[int] = None
    unit_no: Optional[int] = None
    co_code: Optional[str] = None
    bloom_level: str = "Understand"
    difficulty: str = "Medium"
    options: Optional[list[str]] = None
    correct_option: Optional[int] = None

    _ints = field_validator("marks", "unit_no", "correct_option", mode="before")(classmethod(
        lambda cls, v: _int_like(v)))


class ImportedQuestionList(BaseModel):
    questions: list[ImportedQuestion]


def _clean_imported(items: list[ImportedQuestion], units: list[dict], cos: list[dict]) -> list[dict]:
    valid_units = {u["unit_no"] for u in units}
    valid_cos = {c["co_code"] for c in cos}
    out = []
    for q in items:
        text = re.sub(r"\s+", " ", q.text or "").strip()
        if len(text) < 6:
            continue
        qtype = (q.type or "short").lower()
        qtype = qtype if qtype in ("mcq", "short", "long", "fill") else "short"
        options = [o.strip() for o in (q.options or []) if o and o.strip()] or None
        if qtype == "mcq" and (not options or len(options) < 2):
            qtype, options = "short", None
        marks = q.marks if q.marks and 0 < q.marks <= 100 else (1 if qtype in ("mcq", "fill") else 2)
        unit_no = q.unit_no if q.unit_no in valid_units else None
        co = (q.co_code or "").upper().replace(" ", "")
        if co not in valid_cos:
            co = f"CO{unit_no}" if unit_no and f"CO{unit_no}" in valid_cos else None
        correct = q.correct_option if options and q.correct_option is not None \
            and 0 <= q.correct_option < len(options) else None
        out.append({"text": text, "type": qtype, "marks": int(marks), "unit_no": unit_no, "co_code": co,
                    "bloom_level": _normalise_choice(q.bloom_level, BLOOMS, "Understand"),
                    "difficulty": _normalise_choice(q.difficulty, DIFFS, "Medium"),
                    "options": options if qtype == "mcq" else None, "correct_option": correct})
    return out


def split_paper_text(text: str) -> list[ImportedQuestion]:
    """Offline splitter for a printed question paper: numbered lines become questions,
    (a)-(d) options become MCQ options, and '(5 marks)' / '[5]' becomes the marks."""
    q_start = re.compile(r"^(?:Q\.?\s*)?(\d{1,2})\s*[.)\]:-]\s*(.+)$", re.I)
    opt_split = re.compile(r"\(\s*([a-d])\s*\)\s*", re.I)
    marks_re = re.compile(r"[\(\[]\s*(\d{1,2})\s*(?:marks?|m)?\s*[\)\]]\s*$", re.I)
    section_marks = re.compile(r"(\d{1,2})\s*(?:x|×|\*)\s*(\d{1,2})\s*=\s*\d+|carries\s+(\d{1,2})\s+marks?", re.I)
    items: list[ImportedQuestion] = []
    explicit: set[int] = set()
    current: ImportedQuestion | None = None
    default_marks = None

    def add_options(q: ImportedQuestion, line: str) -> bool:
        parts = opt_split.split(line)
        if len(parts) < 3 or parts[0].strip():
            return False
        opts = [parts[k].strip() for k in range(2, len(parts), 2) if parts[k].strip()]
        if not opts:
            return False
        q.options = (q.options or []) + opts
        q.type = "mcq"
        return True

    for raw in (text or "").splitlines():
        ln = raw.strip()
        if not ln:
            continue
        if re.match(r"^(part|section)\s+[a-e]\b", ln, re.I):
            m = section_marks.search(ln)
            default_marks = int(m.group(2) or m.group(3)) if m else None
            current = None
            continue
        m = section_marks.search(ln)
        if m and len(ln) < 120 and not q_start.match(ln):
            default_marks = int(m.group(2) or m.group(3))
            continue
        mq = q_start.match(ln)
        if mq:
            body = mq.group(2).strip()
            current = ImportedQuestion(text=body, marks=default_marks)
            # options written on the same line as the question
            first_opt = opt_split.search(body)
            if first_opt and first_opt.start() > 10 and len(opt_split.findall(body)) >= 2:
                current.text = body[:first_opt.start()].strip()
                add_options(current, body[first_opt.start():])
            items.append(current)
        elif current is not None and add_options(current, ln):
            continue
        elif current is not None and len(ln) < 300:
            current.text = (current.text + " " + ln).strip()
        else:
            continue
        if current is not None:
            mk = marks_re.search(current.text)
            if mk:
                current.marks = int(mk.group(1))
                current.text = marks_re.sub("", current.text).strip()
                explicit.add(id(current))
    for q in items:
        if q.type != "mcq":
            low = q.text.lower()
            q.type = "fill" if "___" in q.text or "fill in" in low else (
                "long" if (q.marks or 0) >= 5 or low.startswith(("explain in detail", "describe", "discuss"))
                else "short")
        _apply_mock_tags(q)
    return items


def _apply_mock_tags(q: ImportedQuestion) -> None:
    c = _mock_classify(q.text, q.marks or 2)
    q.bloom_level, q.difficulty = c.bloom_level, c.difficulty


def _guess_unit(text: str, units: list[dict]) -> int | None:
    words = set(_tokens(text))
    best, best_score = None, 0
    for u in units:
        vocab = set(_tokens(" ".join([u["title"], *u.get("topics", [])])))
        score = len(words & vocab)
        if score > best_score:
            best, best_score = u["unit_no"], score
    return best


def _merge_with_layout(ai_items: list[dict], text: str, units: list[dict], cos: list[dict]) -> list[dict]:
    """Small local models often drop MCQ options or mis-read marks. The rule-based splitter is reliable for
    the LAYOUT (text, options, marks, type), the AI for the TAGS (unit, CO, Bloom, difficulty): combine them."""
    layout = _clean_imported(split_paper_text(text), units, cos)
    if not layout:
        return ai_items
    key = lambda t: re.sub(r"[^a-z0-9]", "", t.lower())[:40]  # noqa: E731
    by_key = {key(q["text"]): q for q in layout}
    pairs = list(zip(ai_items, layout)) if len(layout) == len(ai_items) else \
        [(a, by_key.get(key(a["text"]))) for a in ai_items]
    out = []
    for a, lay in pairs:
        if lay:
            a = {**a, "text": lay["text"], "type": lay["type"], "options": lay["options"],
                 "correct_option": lay["correct_option"] if lay["options"] else None,
                 "marks": lay["marks"] if lay["marks"] else a["marks"]}
        out.append(a)
    return out


def extract_paper_questions(*, subject_name: str, units: list[dict], cos: list[dict], text: str = "",
                            images: list[bytes] | None = None) -> tuple[list[dict], str]:
    """Split a previous-year paper into tagged questions. Returns (questions, method)."""
    syllabus = _fmt_syllabus(units)
    co_txt = "\n".join(f"{c['co_code']}: {c['description']}" for c in cos)
    if images and not is_mock():
        from google.genai import types
        prompt = READ_PAPER_PROMPT = prompts.READ_PAPER_IMAGES.format(  # noqa: F841
            pages=len(images), subject_name=subject_name, syllabus=syllabus, cos=co_txt)
        parts = [prompt] + [types.Part.from_bytes(data=b, mime_type="image/jpeg") for b in images]
        out: ImportedQuestionList = _call_json(parts, ImportedQuestionList, temperature=0.0, budget=120.0)
        return _clean_imported(out.questions, units, cos), "AI (photo)"
    if images:
        raise AIServiceError("Reading photos needs a real AI model. Upload a PDF/DOCX/TXT, or switch the AI engine.")
    if not is_mock():
        try:
            out = _call_json(prompts.EXTRACT_PAPER_QUESTIONS.format(
                subject_name=subject_name, syllabus=syllabus, cos=co_txt, text=text[:14000]),
                ImportedQuestionList, temperature=0.0, budget=120.0)
            cleaned = _clean_imported(out.questions, units, cos)
            if cleaned:
                return _merge_with_layout(cleaned, text, units, cos), "AI"
        except AIServiceError as exc:
            log.warning("AI paper import failed, using the offline splitter: %s", exc)
    items = split_paper_text(text)
    for q in items:
        q.unit_no = q.unit_no or _guess_unit(q.text, units)
    return _clean_imported(items, units, cos), "Offline splitter"
