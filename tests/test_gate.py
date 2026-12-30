"""The gate: what blocks, what warns, what passes."""

import json
from pathlib import Path

import pytest

from src.gate import check, validate_preserved_facts

DATA = Path(__file__).resolve().parent.parent / "eval" / "data"


def codes(result, severity=None):
    return {f["code"] for f in result["findings"] if severity is None or f["severity"] == severity}


# --- the bootcamp team's original guarantees still hold -------------------


def test_bootcamp_checks():
    assert validate_preserved_facts("الرسوم 250 ريال خلال 15 يوماً", "الرسوم 250 ريال خلال 15 يوماً بس أوضح")["passed"]
    assert not validate_preserved_facts("الرسوم 250 ريال", "الرسوم غير محددة")["passed"]
    assert validate_preserved_facts("الرسوم ٢٥٠ ريال", "الرسوم 250 ريال بس أوضح")["passed"]
    assert not validate_preserved_facts("الرسوم ٢٥٠ ريال", "الرسوم غير محددة")["passed"]


# --- errors ------------------------------------------------------------------


@pytest.mark.parametrize(
    "source,output,code",
    [
        ("حتى 15 نوفمبر", "حتى 15 ديسمبر", "changed"),
        ("الرسوم 250 ريال", "الرسوم 25 ريال", "changed"),
        ("خلال 90 يوماً", "خلال تسعة أشهر", "changed"),
        ("من الساعة 11 مساءً", "من الساعة 23:11", "changed"),
        ("يدفع 300 ريال خلال 60 يوماً", "يدفع ريال خلال يوم", "missing"),
        ("تُضاعف الغرامة البالغة 500 ريال", "تصبح الغرامة 500 ريال ثم 1000 ريال", "added"),
        ("ادفع قبل 15 نوفمبر", "ادفع بعد 15 نوفمبر", "relation_changed"),
        ("ادفع الرسوم قبل هذا الموعد", "ادفع الرسوم بعد هذا الموعد", "relation_changed"),
        ("خصم 10% خلال 7 أيام وإلا غرامة 2%", "7 10% 2%", "not_arabic"),
        ("تُفرض غرامة 500 ريال على عدم ربط حزام الأمان", "تُ imposed غرامة 500 ريال على عدم ربط حزام الأمان", "latin_added"),
        ("تبدأ المرحلة يوم الأحد", "تبدأ المرحلة يوم 的 الأحد", "foreign_script"),
        ("الرسوم 500 ريال", "الرسوم 500 دولار", "unit_changed"),
    ],
)
def test_blocks(source, output, code):
    result = check(source, output)
    assert not result["passed"]
    assert code in codes(result, "error")


def test_truncation_flag_blocks():
    assert "truncated" in codes(check("الرسوم 250 ريال", "الرسوم 250 ريال", truncated=True), "error")


def test_most_content_lost_blocks():
    src = "يجب على جميع المقيمين تحديث بيانات الإقامة خلال المدة المحددة وإلا تطبق غرامة عن كل شهر تأخير"
    assert "content_lost" in codes(check(src, "تحديث البيانات"), "error")


# --- equivalent rewrites pass ------------------------------------------------


@pytest.mark.parametrize(
    "source,output",
    [
        ("الرسوم ٢٥٠ ريالاً", "الرسوم 250 ريال"),
        ("غرامة تصل إلى 1000 ريال", "غرامة تصل إلى ألف ريال"),
        ("خلال 14 يوماً", "خلال أسبوعين"),
        ("من الساعة التاسعة صباحاً حتى الخامسة مساءً", "من 9 صباحاً حتى 5 مساءً"),
        ("حتى 15 نوفمبر", "حتى 15 تشرين الثاني"),
        ("الغرامة 1,500 ريال", "الغرامة 1500 ريال"),
        ("خصم خمسة عشر بالمئة", "خصم 15%"),
    ],
)
def test_equivalent_rewrites_pass(source, output):
    result = check(source, output)
    assert result["passed"], result["findings"]


def test_repeating_a_fact_is_not_adding_one():
    assert check("الغرامة 100 ريال", "الغرامة 100 ريال. نعم، 100 ريال.")["passed"]


# --- warnings (shown, never blocking on their own) -----------------------------


@pytest.mark.parametrize(
    "source,output,code",
    [
        ("لا يُسمح بالدخول بعد بدء الاختبار", "يُسمح بالدخول بعد بدء الاختبار", "negation_lost"),
        ("يُسمح بالدخول", "لا يُسمح بالدخول", "negation_added"),
        ("يحق لك الاسترداد بشرط الاحتفاظ بالفاتورة", "يحق لك الاسترداد مع الحفاظ على الفاتورة", "condition_lost"),
        ("الدخول مجاني أيام الثلاثاء فقط", "الدخول مجاني يوم الثلاثاء", "restriction_lost"),
        ("يحق لك استرداد كامل المبلغ", "يحق لك استرداد المبلغ", "scope_lost"),
        ("يجوز لك إنهاء العقد", "يجب عليك إنهاء العقد", "permission_to_obligation"),
        ("قد يتم تمديد الفترة", "سيتم تمديد الفترة", "hedge_lost"),
        ("يجب التجديد", "يجب التجديد وإلا ستُفرض غرامة", "penalty_added"),
        ("خلال 7 أيام من تاريخ الإصدار", "خلال 7 أيام", "anchor_lost"),
        ("بإشعار قبل 60 يوماً على الأقل", "بإشعار قبل 60 يوماً", "bound_lost"),
        ("تُشير الأمانة إلى ضرورة تجديد الرخصة", "توصي الأمانة بتجديد الرخصة", "obligation_lost"),
        ("ممنوع استخدام الجوال داخل القاعة", "ممنوع استخدام الجوال داخل", "ends_mid_phrase"),
    ],
)
def test_warnings(source, output, code):
    result = check(source, output)
    assert code in codes(result, "warning")


def test_otherwise_rewritten_as_if_not_is_not_an_added_negation():
    src = "ادفع خلال 7 أيام، وإلا تُطبق غرامة 2%"
    out = "ادفع خلال 7 أيام. إذا لم تدفع، تُطبق غرامة 2%"
    assert "negation_added" not in codes(check(src, out))


def test_explicit_negation_with_otherwise_in_source_is_still_caught():
    src = "يجب تحديث البيانات خلال 15 يوماً، وإلا سيتم تعليق الخدمة"
    out = "لا يجب تحديث البيانات خلال 15 يوماً، وإلا سيتم تعليق الخدمة"
    assert "negation_added" in codes(check(src, out))


# --- findings carry what the interface needs ------------------------------------


def test_fact_statuses_and_spans():
    src, out = "ادفع 250 ريالاً قبل 15 نوفمبر", "ادفع 250 ريال قبل 16 نوفمبر"
    result = check(src, out)
    statuses = {f["text"]: f["status"] for f in result["facts"]}
    assert statuses == {"250 ريالاً": "preserved", "15 نوفمبر": "changed"}
    changed = next(f for f in result["facts"] if f["status"] == "changed")
    assert out[changed["output"]["start"]:changed["output"]["end"]] == "16 نوفمبر"


# --- regression guard on the real bootcamp outputs -------------------------------


def test_real_bootcamp_outputs():
    rows = [json.loads(l) for l in (DATA / "recorded_outputs.jsonl").read_text(encoding="utf-8").splitlines() if l]
    for r in rows:
        result = check(r["source"], r["output"])
        if r["label"] == "critical":
            assert result["findings"], f"{r['id']} is critical but nothing was flagged"
        else:
            assert not result["findings"], f"{r['id']} is ok but was flagged: {result['findings']}"
