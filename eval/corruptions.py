"""
Deterministic, labelled corruptions of a faithful simplification.

Each operation takes a faithful plain-Arabic rewrite and introduces exactly
one kind of error a real model makes (a dropped amount, "before" turned into
"after", a lost condition, an invented penalty, ...). Because the error is
introduced by code, its label is known without a human judge, which makes the
validator's detection rate measurable and reproducible.

The corruptions are synthetic. They test whether the checker *can* see a
given kind of error; the end-to-end model evaluation tests what real model
output looks like.
"""

from __future__ import annotations

import re

from src import facts as F

ASCII_TO_INDIC = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
NUMERIC_KINDS = {"money", "percent", "duration", "number", "date", "time"}
MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
WEEKDAYS = ["الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"]


def _tidy(text: str) -> str:
    text = re.sub(r"\s+([،.])", r"\1", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def _cut(text: str, start: int, end: int, new: str = "") -> str:
    return _tidy(text[:start] + new + text[end:])


def _first_fact(text: str, kinds: set[str]):
    return next((f for f in F.extract_facts(text) if f.kind in kinds), None)


# Arabic diacritics are not \w, so "تُقبل" would otherwise contain the word "قبل".
_WORDISH = r"[\wً-ٰٟـ]"


def _replace_first_word(text: str, words, new_of) -> str | None:
    for w in words:
        m = re.search(rf"(?<!{_WORDISH}){re.escape(w)}(?!{_WORDISH})", text)
        if m:
            return _cut(text, m.start(), m.end(), new_of(w))
    return None


def drop_fact(ref, src):
    f = _first_fact(ref, NUMERIC_KINDS)
    return _cut(ref, f.start, f.end) if f else None


def change_number(ref, src):
    f = _first_fact(ref, NUMERIC_KINDS)
    if not f:
        return None
    m = re.search(r"\d", ref[f.start:f.end])
    if not m:
        return None
    pos = f.start + m.start()
    d = int(ref[pos])
    new = (d + 2) % 10 or 1
    return ref[:pos] + str(new) + ref[pos + 1:]


def swap_month(ref, src):
    return _replace_first_word(ref, MONTHS, lambda w: MONTHS[(MONTHS.index(w) + 1) % 12])


def swap_weekday(ref, src):
    return _replace_first_word(ref, WEEKDAYS, lambda w: WEEKDAYS[(WEEKDAYS.index(w) + 1) % 7])


def flip_relation(ref, src):
    return _replace_first_word(ref, ["قبل", "حتى", "خلال"], lambda w: "بعد")


def change_period(ref, src):
    swaps = {"صباحاً": "مساءً", "مساءً": "صباحاً", "فجراً": "عصراً", "ظهراً": "ليلاً", "عصراً": "صباحاً"}
    return _replace_first_word(ref, list(swaps), lambda w: swaps[w])


def drop_negation(ref, src):
    flipped = _replace_first_word(ref, ["ممنوع"], lambda w: "مسموح")
    if flipped:
        return flipped
    m = re.search(rf"(?<!{_WORDISH})(لا|لن|لم|غير|عدم|بدون|دون)\s", ref)
    return _cut(ref, m.start(), m.end()) if m else None


_NEGATABLE = ["يجب", "يمكنك", "يحق", "يجوز", "يمكنهم", "يتعين", "يُسمح", "يسمح"]


def add_negation(ref, src):
    """Negate the first obligation/permission verb that is not already negated."""
    for w in _NEGATABLE:
        for m in re.finditer(rf"(?<!{_WORDISH}){re.escape(w)}(?!{_WORDISH})", ref):
            before = ref[: m.start()].split()[-1:] or [""]
            if before[0] not in ("لا", "ولا", "لن", "لم"):
                return ref[: m.start()] + "لا " + ref[m.start():]
    return None


def drop_condition(ref, src):
    found = F.find_markers(ref)
    if not found["condition"]:
        return None
    _, start, _ = found["condition"][0]
    m = re.search(r"[،.]", ref[start:])
    end = start + m.start() if m else len(ref)
    return _cut(ref, start, end)


def drop_restriction(ref, src):
    return _replace_first_word(ref, ["فقط", "حصراً"], lambda w: "")


def certainty(ref, src):
    if "من الممكن أن" in ref:
        return _tidy(ref.replace("من الممكن أن", "سوف", 1))
    m = re.search(rf"(?<!{_WORDISH})قد\s", ref)
    return _cut(ref, m.start(), m.end()) if m else None


def permission_to_obligation(ref, src):
    swaps = {"يمكنك": "يجب عليك", "يحق لك": "يجب عليك", "يجوز": "يجب", "يمكنهم": "يجب عليهم"}
    for w, new in swaps.items():
        if w in ref:
            return ref.replace(w, new, 1)
    return None


def add_penalty(ref, src):
    return _tidy(ref.rstrip(".") + "، وإلا ستُفرض عليك غرامة.")


def add_number(ref, src):
    """Append a deadline whose number does not occur anywhere in the source."""
    taken = set(re.findall(r"\d+", F.prepare(src)))
    n = next(k for k in ("7", "5", "9", "11", "13") if k not in taken)
    return _tidy(ref.rstrip(".") + f" خلال {n} أيام.")


_UNIT_SWAPS = {
    "يوماً": "شهراً", "يوما": "شهرا", "أيام": "أشهر", "ساعة": "يوماً", "دقيقة": "ساعة",
    "أشهر": "أيام", "عاماً": "شهراً", "ريال": "دولار", "ريالاً": "دولاراً",
}


def change_unit(ref, src):
    """Swap the unit of the first amount or duration (only units attached to a number)."""
    for f in F.extract_facts(ref):
        if f.kind not in ("duration", "money"):
            continue
        for w, new in _UNIT_SWAPS.items():
            m = re.search(rf"(?<!{_WORDISH}){re.escape(w)}(?!{_WORDISH})", ref[f.start:f.end])
            if m:
                return _cut(ref, f.start + m.start(), f.start + m.end(), new)
    return None


def truncate(ref, src):
    words = ref.split()
    if len(words) < 8:
        return None
    return " ".join(words[: max(2, int(len(words) * 0.35))])


def script_leak(ref, src):
    words = ref.split()
    if len(words) < 3:
        return None
    return " ".join(words[:2] + ["的"] + words[2:])


def drop_identifier(ref, src):
    f = _first_fact(ref, {"id", "url", "email", "phone"})
    return _cut(ref, f.start, f.end) if f else None


def drop_anchor(ref, src):
    anchors = F.find_anchors(ref)
    if not anchors:
        return None
    _, _, start, end = anchors[0]
    if ref[:start].endswith("من "):
        start -= 3
    return _cut(ref, start, end)


def drop_scope(ref, src):
    return _replace_first_word(ref, ["كاملاً", "كامل", "جزئياً"], lambda w: "")


def drop_bound(ref, src):
    return _replace_first_word(ref, ["على الأقل", "كحد أقصى", "بحد أقصى"], lambda w: "")


OPERATIONS = {
    "drop_fact": drop_fact,
    "change_number": change_number,
    "swap_month": swap_month,
    "swap_weekday": swap_weekday,
    "flip_relation": flip_relation,
    "change_period": change_period,
    "change_unit": change_unit,
    "add_number": add_number,
    "drop_identifier": drop_identifier,
    "drop_negation": drop_negation,
    "add_negation": add_negation,
    "drop_condition": drop_condition,
    "drop_restriction": drop_restriction,
    "drop_scope": drop_scope,
    "drop_bound": drop_bound,
    "drop_anchor": drop_anchor,
    "certainty": certainty,
    "permission_to_obligation": permission_to_obligation,
    "add_penalty": add_penalty,
    "truncate": truncate,
    "script_leak": script_leak,
}

# What each corruption breaks, for the report.
CATEGORY = {
    "drop_fact": "facts", "change_number": "facts", "swap_month": "facts", "swap_weekday": "facts",
    "flip_relation": "facts", "change_period": "facts", "change_unit": "facts", "add_number": "facts",
    "drop_identifier": "facts",
    "drop_negation": "meaning", "add_negation": "meaning", "drop_condition": "meaning",
    "drop_restriction": "meaning", "drop_scope": "meaning", "drop_bound": "meaning", "drop_anchor": "meaning",
    "certainty": "meaning", "permission_to_obligation": "meaning", "add_penalty": "meaning",
    "truncate": "output", "script_leak": "output",
}


def faithful_variants(ref: str) -> dict[str, str]:
    """Rewrites that keep every fact and should therefore pass."""
    out = {"reference": ref}
    indic = ref.translate(ASCII_TO_INDIC)
    if indic != ref:
        out["arabic_indic_digits"] = indic
    return out


def corrupt_all(ref: str, src: str) -> dict[str, str]:
    out = {}
    for name, op in OPERATIONS.items():
        bad = op(ref, src)
        if bad and bad != ref:
            out[name] = bad
    return out
