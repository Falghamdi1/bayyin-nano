# FROZEN BASELINE: the gate in notebooks/arabic_simplifier.ipynb (Colab version, most complete pre-existing gate)
# Copied verbatim from that notebook so the evaluation can compare against it.
# Do not edit. The live gate is src/gate.py.
import re
import unicodedata

from collections import Counter

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
NUMBER_PATTERN = re.compile(r"(?<![0-9])[+-]?[0-9]+(?:[./:\-][0-9]+)*(?:\s*[%٪])?")
MONTHS = (
    "يناير", "فبراير", "مارس", "ابريل", "مايو", "يونيو", "يوليو", "اغسطس",
    "سبتمبر", "اكتوبر", "نوفمبر", "ديسمبر", "محرم", "صفر", "ربيع الاول",
    "ربيع الاخر", "ربيع الثاني", "جمادى الاولى", "جمادى الاخرة", "جمادى الثانية",
    "رجب", "شعبان", "رمضان", "شوال", "ذو القعدة", "ذي القعدة", "ذو الحجة", "ذي الحجة",
)
DAYS = ("الاحد", "الاثنين", "الثلاثاء", "الاربعاء", "الخميس", "الجمعة", "السبت")
MONTH_PATTERN = "(?:" + "|".join(re.escape(m) for m in sorted(MONTHS, key=len, reverse=True)) + ")"
CALENDAR_PATTERN = re.compile(
    r"(?<!\w)(?:[وف]?[بكل]?)(" +
    "|".join(re.escape(m) for m in sorted(MONTHS + DAYS, key=len, reverse=True)) + r")(?!\w)"
)
DAY_MONTH_PATTERN = re.compile(r"(?<!\d)\d{1,2}\s+" + MONTH_PATTERN + r"(?:\s+\d{4})?(?!\w)")
NUMERIC_DATE_PATTERN = re.compile(r"(?<!\d)\d{1,4}[/\-]\d{1,2}[/\-]\d{1,4}(?!\d)")


def normalize_facts(text):
    text = unicodedata.normalize("NFKC", text).translate(DIGITS)
    text = text.replace("٫", ".").replace("٬", "").replace("٪", "%")
    text = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", text)
    text = re.sub(r"[\u064b-\u065f\u0670ـ]", "", text)
    text = text.translate(str.maketrans("أإآ", "ااا"))
    return re.sub(r"\s+", " ", text).strip()


def extract_numbers(text):
    return Counter(re.sub(r"\s+", "", m.group())
                   for m in NUMBER_PATTERN.finditer(normalize_facts(text)))


def extract_dates(text):
    text = normalize_facts(text)
    return Counter(CALENDAR_PATTERN.findall(text) + DAY_MONTH_PATTERN.findall(text) +
                   NUMERIC_DATE_PATTERN.findall(text))


def validate_preserved_facts(original, simplified):
    before_n, after_n = extract_numbers(original), extract_numbers(simplified)
    before_d, after_d = extract_dates(original), extract_dates(simplified)
    changes = {
        "missing_numbers": sorted((before_n - after_n).elements()),
        "added_numbers": sorted((after_n - before_n).elements()),
        "missing_dates": sorted((before_d - after_d).elements()),
        "added_dates": sorted((after_d - before_d).elements()),
    }
    checked = bool(before_n or before_d)
    return {
        **changes,
        "original_numbers": sorted(before_n.elements()),
        "simplified_numbers": sorted(after_n.elements()),
        "facts_detected": checked,
        "passed": bool(simplified.strip()) and not any(changes.values()),
    }
