"""
Bayyin · بيّن — the pipeline

input -> validate -> build the prompt -> ONE model call -> tidy -> check
(the gate) -> return. Nothing here is a second model call.
"""

from __future__ import annotations

import re
import unicodedata

from . import facts, gate, model, prompts

# Chat-control markers are never part of a real notice.
CONTROL_MARKERS = ("<|im_start|>", "<|im_end|>", "<|endoftext|>", "[INST]", "[/INST]", "<<SYS>>", "<</SYS>>", "<s>", "</s>")
_LEAD_IN = re.compile(r"^\s*(?:النص المبسّط|النص المبسط|الصياغة المبسّطة|الصياغة المبسطة|إليك[^:\n]{0,40})\s*:\s*")


def has_arabic_letters(text: str) -> bool:
    return any("ARABIC" in unicodedata.name(c, "") and unicodedata.category(c).startswith("L") for c in text)


def validate_input(original) -> str | None:
    if not isinstance(original, str) or not original.strip():
        return "الرجاء إدخال نص."
    if len(original) > prompts.MAX_INPUT_CHARS:
        return f"النص أطول من {prompts.MAX_INPUT_CHARS} حرف. أدخل فقرة أقصر."
    if not has_arabic_letters(original):
        return "الرجاء إدخال إشعار باللغة العربية."
    if any(marker in original for marker in CONTROL_MARKERS):
        return "النص يحتوي على رموز تحكم غير مقبولة. أدخل نص الإشعار فقط."
    return None


def tidy(reply: str) -> str:
    """Remove a lead-in such as "النص المبسّط:" and wrapping quotes. Never
    touches the content itself: deleting characters is how the bootcamp
    notebooks turned "تشير" into "ت"."""
    text = _LEAD_IN.sub("", reply.strip())
    if len(text) > 2 and text[0] in "\"«“" and text[-1] in "\"»”":
        text = text[1:-1].strip()
    return text


def simplify_and_validate(original: str) -> dict:
    error = validate_input(original)
    if error:
        return {"error": error}
    original = original.strip()

    result = model.ask(
        prompts.build_messages(original),
        max_new_tokens=prompts.max_new_tokens_for(original),
        allow_latin=bool(re.search(r"[A-Za-z]", original)),
    )
    simplified = tidy(result["reply"])
    check = gate.check(original, simplified, truncated=result["truncated"])

    return {
        "original": original,
        "simplified": simplified,
        "gate_passed": check["passed"],
        "facts_detected": check["facts_detected"],
        "facts": check["facts"],
        "added": check["added"],
        "findings": check["findings"],
        "missing_numbers": check["missing_numbers"],
        "input_tokens": result["input_tokens"],
        "output_tokens": result["output_tokens"],
        "truncated": result["truncated"],
        "disclosure": prompts.DISCLOSURE,
        "error": None,
    }


def source_facts(original: str) -> list[dict]:
    """Facts found in the notice itself, extracted by code before any model call."""
    return [f.to_dict() for f in facts.extract_facts(original)]
