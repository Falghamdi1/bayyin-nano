"""
Bayyin · بيّن — the gate

Verification is code, not a second model call: one generation per notice,
then this module compares the simplified text against the original.

History: the bootcamp version compared the *sets* of digits in both texts
(after normalising Arabic-Indic digits, a bug the team had already found and
fixed once). That catches a dropped "250", but it passes a reply that is
nothing but "7 10% 2%", it is fooled by stray digits appended at the end, and
it cannot see a month that changed, "before" that became "after", a dropped
condition, or a number written as a word. The frozen original lives in
eval/baselines/gate_v1.py so every improvement here can be measured against it.

This version compares typed facts (src/facts.py) and reports findings:

  error   — blocks the "verified" state: a fact is missing, changed or
            added; a deadline's direction flipped; the reply is not Arabic,
            is truncated, or lost most of the content.
  warning — shown for review: meaning markers that are present on one side
            only (negation, conditions, restrictions, obligation, scope,
            possibility, penalties). These are heuristics, so they never
            block on their own.

Passing means only that these checks found no mismatch. It does not prove
the meaning was preserved; the interface says so.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from . import facts as F

RELATION_WORDS = {"by": "قبل/حتى", "within": "خلال", "from": "من/بعد", "for": "لمدة"}


@dataclass
class Finding:
    code: str
    severity: str  # "error" | "warning"
    message: str
    source: dict | None = None
    output: dict | None = None


def _q(fact: F.Fact) -> str:
    return f"«{fact.text}»"


def _pair_facts(src: list[F.Fact], out: list[F.Fact]):
    """Match source facts to output facts. Returns (statuses, added_output_facts)."""
    statuses = [{"fact": s, "status": "missing", "match": None} for s in src]
    used = [False] * len(out)

    # 1. Same fact, same value.
    for st in statuses:
        for k, o in enumerate(out):
            if not used[k] and st["fact"].same_as(o):
                used[k] = True
                st["status"], st["match"] = "preserved", o
                break

    # 2. Same number, different or missing unit ("500 ريال" -> "500").
    for st in statuses:
        s = st["fact"]
        if st["status"] != "missing" or s.kind not in F.QUANTITY_KINDS or s.value is None:
            continue
        for k, o in enumerate(out):
            if used[k] or o.kind not in F.QUANTITY_KINDS or o.value is None:
                continue
            if round(o.value, 4) == round(s.value, 4):
                used[k] = True
                st["match"] = o
                if o.kind == "number":
                    st["status"] = "unit_dropped"
                elif s.kind == "number":
                    st["status"] = "unit_added"
                else:
                    st["status"] = "unit_changed"
                break

    # 3. A numeric date written out with a month name: "٢٤/٦/٢٠٢٥" -> "24 يونيو 2025".
    for st in statuses:
        s = st["fact"]
        if st["status"] != "missing" or s.kind != "date" or s.key[1] != "numeric":
            continue
        a, b, c = s.key[2:]
        day, month, year = (c, b, a) if a >= 1000 else (a, b, c)
        calendar = "hijri" if 1300 <= year < 1600 else "gregorian"
        for k, o in enumerate(out):
            if not used[k] and o.kind == "date" and o.key[1:] == (calendar, month, day):
                used[k] = True
                st["status"], st["match"] = "preserved", o
                for y, oy in enumerate(out):
                    if not used[y] and oy.kind == "number" and oy.value == year:
                        used[y] = True
                        break
                break

    # Output facts that match nothing in the source. A repeat of a source
    # fact is not new information, so it is not "added".
    added = [o for k, o in enumerate(out) if not used[k] and not any(o.same_as(s) for s in src)]

    # 4. A missing fact plus an added fact of the same kind reads as "changed".
    for st in statuses:
        if st["status"] != "missing":
            continue
        for o in added:
            if o.kind == st["fact"].kind:
                st["status"], st["match"] = "changed", o
                added.remove(o)
                break

    return statuses, added


def _fact_findings(statuses, added) -> list[Finding]:
    findings = []
    for st in statuses:
        s, o, status = st["fact"], st["match"], st["status"]
        sd, od = s.to_dict(), (o.to_dict() if o else None)
        if status == "missing":
            findings.append(Finding("missing", "error", f"{s.label} {_q(s)} موجود في الأصل ومفقود في الصياغة.", sd))
        elif status == "changed":
            findings.append(
                Finding("changed", "error", f"{s.label} تغيّر: {_q(s)} في الأصل و{_q(o)} في الصياغة.", sd, od)
            )
        elif status == "unit_changed":
            findings.append(
                Finding("unit_changed", "error", f"الرقم نفسه بوحدة مختلفة: {_q(s)} في الأصل و{_q(o)} في الصياغة.", sd, od)
            )
        elif status == "unit_dropped":
            findings.append(
                Finding("unit_dropped", "warning", f"{_q(s)} ظهر في الصياغة بدون وحدته: {_q(o)}.", sd, od)
            )
        elif status == "unit_added":
            findings.append(
                Finding("unit_added", "warning", f"الصياغة أضافت وحدة غير مذكورة: {_q(s)} أصبح {_q(o)}.", sd, od)
            )
        if o is not None and s.relation and o.relation:
            a, b = F.RELATION_CLASS[s.relation], F.RELATION_CLASS[o.relation]
            if a != b:
                severe = {a, b} == {"deadline", "start"}
                findings.append(
                    Finding(
                        "relation_changed" if severe else "relation_shifted",
                        "error" if severe else "warning",
                        f"اتجاه الموعد تغيّر: «{RELATION_WORDS[s.relation]}» {_q(s)} في الأصل، "
                        f"و«{RELATION_WORDS[o.relation]}» {_q(o)} في الصياغة.",
                        sd,
                        od,
                    )
                )
    for o in added:
        findings.append(
            Finding("added", "error", f"{o.label} {_q(o)} في الصياغة وغير موجود في الأصل.", None, o.to_dict())
        )
    return findings


def _marker_findings(original: str, simplified: str) -> list[Finding]:
    ms, mo = F.find_markers(original), F.find_markers(simplified)

    def first(found, group):
        word, start, end = found[group][0]
        return {"text": word, "start": start, "end": end}

    out = []

    def warn(code, message, source=None, output=None):
        out.append(Finding(code, "warning", message, source, output))

    if ms["negation"] and not mo["negation"]:
        s = first(ms, "negation")
        warn("negation_lost", f"في الأصل نفي («{s['text']}») ولا يظهر نفي في الصياغة.", s)
    # "وإلا تُطبق غرامة" (otherwise) is naturally rewritten as "وإذا لم تدفع ...":
    # a negation inside an "if not" clause is not new when the source has "إلا".
    out_neg = [n for n in mo["negation"] if not (ms["except"] and n in mo["neg_in_condition"])]
    if out_neg and not ms["negation"]:
        o = {"text": out_neg[0][0], "start": out_neg[0][1], "end": out_neg[0][2]}
        warn("negation_added", f"في الصياغة نفي («{o['text']}») غير موجود في الأصل.", None, o)

    # "على أن" (proviso) is not checked: it is a requirement in some notices
    # and a plain description in others ("على أن تكون ساعات العمل من ...").
    if ms["condition"] and not mo["condition"]:
        s = first(ms, "condition")
        warn("condition_lost", f"في الأصل شرط أو استثناء («{s['text']}») لا يظهر في الصياغة.", s)

    if ms["restriction"] and not mo["restriction"]:
        s = first(ms, "restriction")
        warn("restriction_lost", f"في الأصل قيد («{s['text']}») لا يظهر في الصياغة.", s)
    for group in ("scope_full", "scope_partial"):
        if ms[group] and not mo[group]:
            s = first(ms, group)
            warn("scope_lost", f"في الأصل كلمة تحدد النطاق («{s['text']}») لا تظهر في الصياغة.", s)
    if ms["scope_partial"] and not ms["scope_full"] and mo["scope_full"]:
        s, o = first(ms, "scope_partial"), first(mo, "scope_full")
        warn("scope_flipped", f"الأصل يقول «{s['text']}» والصياغة تقول «{o['text']}».", s, o)
    if ms["obligation"] and not mo["obligation"]:
        s = first(ms, "obligation")
        warn("obligation_lost", f"الأصل يُلزم («{s['text']}») والصياغة لا تذكر الإلزام.", s)
    if ms["permission"] and not mo["permission"]:
        s = first(ms, "permission")
        if mo["obligation"] and not ms["obligation"]:
            o = first(mo, "obligation")
            warn(
                "permission_to_obligation",
                f"الأصل يذكر إمكانية أو حقاً («{s['text']}») والصياغة تجعله إلزاماً («{o['text']}»).",
                s,
                o,
            )
        elif not mo["obligation"]:
            warn("permission_lost", f"الأصل يذكر حقاً أو إمكانية («{s['text']}») والصياغة لا تذكره.", s)

    out_events: dict[str, set[str]] = {}
    for rel, event, *_ in F.find_events(simplified):
        out_events.setdefault(event, set()).add(F.RELATION_CLASS[rel])
    for rel, event, surface, start, end in F.find_events(original):
        classes = out_events.get(event)
        mine = F.RELATION_CLASS[rel]
        if classes and mine not in classes and {mine} | classes >= {"deadline", "start"}:
            out.append(
                Finding(
                    "relation_changed",
                    "error",
                    f"اتجاه الموعد تغيّر: الأصل يقول «{surface}» والصياغة تعكس الاتجاه.",
                    {"text": surface, "start": start, "end": end},
                )
            )

    out_anchors = {a[0] for a in F.find_anchors(simplified)}
    for stem, surface, start, end in F.find_anchors(original):
        if stem not in out_anchors:
            warn(
                "anchor_lost",
                f"الأصل يحسب الموعد من «{surface}» والصياغة لا تذكر ذلك.",
                {"text": surface, "start": start, "end": end},
            )
    for group, other, name in (("bound_min", "bound_max", "حداً أدنى"), ("bound_max", "bound_min", "حداً أقصى")):
        if ms[group] and not mo[group]:
            s = first(ms, group)
            if mo[other] and not ms[other]:
                o = first(mo, other)
                warn("bound_flipped", f"الأصل يذكر {name} («{s['text']}») والصياغة تذكر العكس («{o['text']}»).", s, o)
            else:
                warn("bound_lost", f"الأصل يذكر {name} («{s['text']}») والصياغة لا تذكره.", s)
    if ms["hedge"] and not mo["hedge"]:
        s = first(ms, "hedge")
        warn("hedge_lost", f"الأصل يذكر احتمالاً («{s['text']}») والصياغة لا تذكره.", s)
    if mo["penalty"] and not ms["penalty"]:
        o = first(mo, "penalty")
        warn("penalty_added", f"الصياغة تذكر عاقبة («{o['text']}») غير مذكورة في الأصل.", None, o)
    return out


def _quality_findings(original: str, simplified: str, truncated: bool) -> list[Finding]:
    out = []
    if not simplified.strip():
        return [Finding("empty", "error", "الصياغة فارغة.")]
    src, res = F.script_stats(original), F.script_stats(simplified)
    if res["foreign_chars"]:
        out.append(
            Finding("foreign_script", "error", f"في الصياغة حروف من لغة أخرى: «{res['foreign_chars'][:12]}».")
        )
    if res["arabic_ratio"] < 0.6 and src["arabic_ratio"] >= 0.6:
        out.append(Finding("not_arabic", "error", "الصياغة ليست نصاً عربياً."))
    if src["arabic_words"] >= 8 and res["arabic_words"] < 0.3 * src["arabic_words"]:
        out.append(
            Finding(
                "content_lost",
                "error",
                f"الصياغة أقصر بكثير من الأصل ({res['arabic_words']} كلمة مقابل {src['arabic_words']})، "
                "وقد تكون معلومات حُذفت.",
            )
        )
    if src["arabic_words"] >= 5 and res["arabic_words"] > 2.2 * src["arabic_words"]:
        out.append(Finding("too_long", "warning", "الصياغة أطول بكثير من الأصل، وقد تتضمن إضافات."))
    if res["latin_letters"] and not src["latin_letters"]:
        # Seen in real output: "تُ imposed غرامة". A notice with no Latin text
        # gives no reason for English words, and a reader may not follow them.
        out.append(Finding("latin_added", "error", "في الصياغة كلمات لاتينية غير موجودة في الأصل."))
    if truncated:
        out.append(Finding("truncated", "error", "الرد وصل إلى حد التوليد وقد يكون غير مكتمل."))
    elif F.ends_mid_phrase(simplified):
        out.append(Finding("ends_mid_phrase", "warning", "الصياغة تنتهي في منتصف جملة، وقد تكون مقطوعة."))
    if F.loose(" ".join(original.split())) == F.loose(" ".join(simplified.split())):
        out.append(Finding("unchanged", "warning", "الصياغة مطابقة للأصل تقريباً، ولم تُبسَّط."))
    return out


def check(original: str, simplified: str, *, truncated: bool = False) -> dict:
    src, out = F.extract_facts(original), F.extract_facts(simplified)
    statuses, added = _pair_facts(src, out)
    findings = _quality_findings(original, simplified, truncated)
    findings += _fact_findings(statuses, added)
    findings += _marker_findings(original, simplified)
    errors = [f for f in findings if f.severity == "error"]
    lost = [st["fact"].text for st in statuses if st["status"] in ("missing", "changed", "unit_changed")]
    return {
        "passed": not errors,
        "facts_detected": bool(src),
        "facts": [
            {**st["fact"].to_dict(), "status": st["status"], "output": st["match"].to_dict() if st["match"] else None}
            for st in statuses
        ],
        "added": [o.to_dict() for o in added],
        "findings": [asdict(f) for f in findings],
        "n_errors": len(errors),
        "n_warnings": len(findings) - len(errors),
        # Kept for callers written against the bootcamp gate.
        "original_numbers": [f.text for f in src],
        "simplified_numbers": [f.text for f in out],
        "missing_numbers": lost,
    }


def validate_preserved_facts(original: str, simplified: str) -> dict:
    """Bootcamp-era name, kept so existing callers and notebooks still work."""
    return check(original, simplified)


def _self_test() -> None:
    # The bootcamp team's original four checks, unchanged.
    assert validate_preserved_facts(
        "الرسوم 250 ريال خلال 15 يوماً", "الرسوم 250 ريال خلال 15 يوماً بس أوضح"
    )["passed"], "self-test failed — the checker itself is broken"
    assert not validate_preserved_facts(
        "الرسوم 250 ريال", "الرسوم غير محددة"
    )["passed"], "self-test failed — should have caught a dropped number"
    assert validate_preserved_facts(
        "الرسوم ٢٥٠ ريال", "الرسوم 250 ريال بس أوضح"
    )["passed"], "self-test failed — Eastern Arabic-Indic digits should match their Western form"
    assert not validate_preserved_facts(
        "الرسوم ٢٥٠ ريال", "الرسوم غير محددة"
    )["passed"], "self-test failed — should catch a dropped Eastern-digit number too"


_self_test()
