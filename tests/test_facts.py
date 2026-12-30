"""Fact extraction: what counts as a fact, and how it is normalised."""

import pytest

from src.facts import extract_facts, find_anchors, find_events, find_markers, prepare


def one(text, kind=None):
    facts = [f for f in extract_facts(text) if kind is None or f.kind == kind]
    assert len(facts) == 1, facts
    return facts[0]


def test_offsets_point_at_the_original_text():
    text = "الرسوم ٢٥٠ ريالاً قبل ١٥ نوفمبر"
    for f in extract_facts(text):
        assert text[f.start:f.end] == f.text


def test_prepare_keeps_length():
    text = "٢٥٠ ۱۵ ٪ ٫ ٬"
    assert len(prepare(text)) == len(text)


@pytest.mark.parametrize(
    "text,key",
    [
        ("الرسوم 250 ريالاً", ("money", "SAR", 250.0)),
        ("الرسوم ٢٥٠ ريال", ("money", "SAR", 250.0)),
        ("الرسوم ۲۵۰ ريال", ("money", "SAR", 250.0)),
        ("الغرامة 1,500 ريال", ("money", "SAR", 1500.0)),
        ("رسوم 12.5 ريال", ("money", "SAR", 12.5)),
        ("غرامة قدرها خمسمائة ريال", ("money", "SAR", 500.0)),
        ("دعم قدره ثلاثة آلاف ريال", ("money", "SAR", 3000.0)),
        ("غرامة تصل إلى ألف ريال", ("money", "SAR", 1000.0)),
        ("خصم 10%", ("percent", 10.0)),
        ("خصم ١٠٪", ("percent", 10.0)),
        ("خصم خمسة عشر بالمئة", ("percent", 15.0)),
        ("خصم 10 في المائة", ("percent", 10.0)),
        ("خلال 60 يوماً", ("duration", "day", 60.0)),
        ("خلال أسبوعين", ("duration", "day", 14.0)),
        ("قبل انتهائها بثلاثين يومًا", ("duration", "day", 30.0)),
        ("لمدة ستة أشهر", ("duration", "month", 6.0)),
        ("لمدة سنتين", ("duration", "month", 24.0)),
        ("قبل الموعد بـ 30 دقيقة", ("duration", "hour", 0.5)),
    ],
)
def test_quantities(text, key):
    f = one(text)
    assert f.key == key


@pytest.mark.parametrize(
    "text,key",
    [
        ("حتى 15 نوفمبر", ("date", "gregorian", 11, 15)),
        ("في 15 تشرين الثاني", ("date", "gregorian", 11, 15)),
        ("يوم 12 رجب", ("date", "hijri", 7, 12)),
        ("في ٢٤/٦/٢٠٢٥", ("date", "numeric", 24, 6, 2025)),
        ("خلال شهر رمضان", ("month", "hijri", 9)),
    ],
)
def test_dates(text, key):
    assert one(text, "date" if "date" in key else "month").key == key


def test_safar_needs_context():
    assert not [f for f in extract_facts("نسبة صفر") if f.kind == "month"]
    assert one("في شهر صفر", "month").key == ("month", "hijri", 2)


@pytest.mark.parametrize(
    "text,minutes",
    [
        ("من الساعة التاسعة صباحاً", 9 * 60),
        ("حتى الخامسة مساءً", 17 * 60),
        ("من الساعة 11 مساءً", 23 * 60),
        ("حتى 5 فجراً", 5 * 60),
        ("حتى الثانية ظهراً", 14 * 60),
        ("الساعة العاشرة صباح يوم الخميس", 10 * 60),
        ("من 23:00", 23 * 60),
        ("الساعة الثامنة والنصف صباحاً", 8 * 60 + 30),
    ],
)
def test_times(text, minutes):
    assert one(text, "time").key == ("time", minutes)


def test_bare_ordinal_is_not_a_time():
    assert not [f for f in extract_facts("المرحلة الثانية") if f.kind == "time"]


def test_weekday_identifier_contact():
    facts = {f.kind: f for f in extract_facts(
        "يوم الأحد، الطلب REQ-2025-004817، الموقع www.example.gov.sa، البريد a@example.gov.sa، الهاتف 920012345"
    )}
    assert facts["weekday"].key == ("weekday", 0)
    assert facts["id"].key == ("id", "REQ-2025-004817")
    assert facts["url"].key == ("url", "www.example.gov.sa")
    assert facts["email"].key == ("email", "a@example.gov.sa")
    assert facts["phone"].key == ("phone", "920012345")


@pytest.mark.parametrize(
    "text,relation",
    [
        ("قبل 15 نوفمبر", "by"),
        ("حتى تاريخ 15 نوفمبر", "by"),
        ("بعد 15 نوفمبر", "from"),
        ("اعتباراً من يوم الأحد الموافق 3 ديسمبر", "from"),
        ("خلال 60 يوماً", "within"),
        ("لمدة 14 يوماً", "for"),
    ],
)
def test_relations(text, relation):
    anchored = [f for f in extract_facts(text) if f.relation]
    assert anchored and anchored[-1].relation == relation


def test_markers():
    m = find_markers("لا يُسمح بالدخول إلا بشرط إبراز البطاقة فقط، وقد يتم التمديد")
    assert m["negation"] and m["condition"] and m["restriction"] and m["hedge"] and m["except"]


def test_qad_with_past_tense_is_not_a_hedge():
    assert not find_markers("قد تم التمديد")["hedge"]


def test_anchors_and_events():
    assert find_anchors("خلال 7 أيام من تاريخ الإصدار")[0][0] == "اصدار"
    assert find_anchors("من تاريخ إصدارها")[0][0] == "اصدار"
    rel, event, *_ = find_events("قبل انتهاء مدته")[0]
    assert (rel, event) == ("by", "end")
    assert find_events("بعد نهاية مدته")[0][:2] == ("from", "end")
