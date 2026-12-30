"""
Bayyin · بيّن — deterministic fact extraction for Arabic notices.

Turns a text into typed, comparable facts: amounts of money, percentages,
durations, plain counts, dates, months, weekdays, clock times, reference
numbers, phone numbers, URLs and e-mail addresses. Dates, times and durations
also carry the word that anchors them ("before", "from", "within", "for"),
because "submit before 15 November" and "submit after 15 November" contain
the same number and mean opposite things.

Everything here is plain code: no model call, no network, and the same input
always gives the same output. Offsets refer to the caller's original string,
so the interface can highlight exactly what was found.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# --------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------

# One-to-one character replacements only: every offset in the prepared text is
# still a valid offset in the original text.
_ONE_TO_ONE = str.maketrans(
    {
        **{chr(0x0660 + i): str(i) for i in range(10)},  # Arabic-Indic digits
        **{chr(0x06F0 + i): str(i) for i in range(10)},  # Extended (Persian/Urdu) digits
        "٫": ".",  # Arabic decimal separator
        "٬": ",",  # Arabic thousands separator
        "٪": "%",  # Arabic percent sign
    }
)

_MARKS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه"})


def prepare(text: str) -> str:
    return text.translate(_ONE_TO_ONE)


def loose(word: str) -> str:
    """Comparison form of a word: no diacritics or tatweel, unified alef/ya/ta."""
    word = unicodedata.normalize("NFKC", word)
    word = _MARKS.sub("", word)
    return word.translate(_LETTERS).lower()


# --------------------------------------------------------------------------
# Tokens
# --------------------------------------------------------------------------


@dataclass
class Token:
    text: str
    start: int
    end: int
    lw: str


_TOKEN_RE = re.compile(r"[^\s،؛؟!?«»\"“”'‘’()\[\]{}…;]+")
_EDGE = ".,:-/–—"


def tokenize(prepared: str) -> list[Token]:
    tokens = []
    for m in _TOKEN_RE.finditer(prepared):
        s, e = m.start(), m.end()
        while s < e and prepared[s] in _EDGE:
            s += 1
        while e > s and prepared[e - 1] in _EDGE:
            e -= 1
        if s < e:
            tokens.append(Token(prepared[s:e], s, e, loose(prepared[s:e])))
    return tokens


# Clitics that attach to the front of an Arabic word. Longest first.
_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "وب", "ول", "وك", "فب", "فل", "و", "ف", "ب", "ل", "ك")


def variants(lw: str):
    """The word itself, then the word with one attached prefix removed."""
    yield lw
    for p in _PREFIXES:
        if lw.startswith(p) and len(lw) - len(p) >= 2:
            rest = lw[len(p):]
            yield rest
            if p in ("وال", "بال", "فال", "كال", "لل"):
                yield "ال" + rest


def _norm_set(words) -> set[str]:
    return {loose(w) for w in words}


def _norm_map(mapping: dict) -> dict:
    return {loose(k): v for k, v in mapping.items()}


def _phrases(entries) -> list[tuple]:
    """[(phrase, value), ...] -> [(tuple_of_loose_words, value), ...], longest first."""
    out = [(tuple(loose(w) for w in phrase.split()), value) for phrase, value in entries]
    return sorted(out, key=lambda pv: -len(pv[0]))


def _token_is(token: Token, words: set[str]) -> str | None:
    for v in variants(token.lw):
        if v in words:
            return v
    return None


def _phrase_at(tokens: list[Token], i: int, phrases) -> tuple | None:
    """Match a phrase starting at token i. Returns (value, n_tokens) or None."""
    for words, value in phrases:
        n = len(words)
        if i + n > len(tokens):
            continue
        first_ok = words[0] in set(variants(tokens[i].lw))
        if first_ok and all(tokens[i + k].lw == words[k] for k in range(1, n)):
            return value, n
    return None


def _phrase_ending_at(tokens: list[Token], k: int, phrases) -> tuple | None:
    """Match a phrase whose last word is token k. Returns (value, n_tokens) or None."""
    for words, value in phrases:
        n = len(words)
        i = k - n + 1
        if i < 0:
            continue
        first_ok = words[0] in set(variants(tokens[i].lw))
        if first_ok and all(tokens[i + j].lw == words[j] for j in range(1, n)):
            return value, n
    return None


# --------------------------------------------------------------------------
# Vocabulary
# --------------------------------------------------------------------------

UNITS = _norm_map(
    {
        "واحد": 1, "واحدة": 1, "واحدا": 1,
        "اثنان": 2, "اثنين": 2, "اثنتان": 2, "اثنتين": 2, "اثنا": 2, "اثني": 2, "اثنتا": 2, "اثنتي": 2,
        "ثلاث": 3, "ثلاثة": 3, "أربع": 4, "أربعة": 4, "خمس": 5, "خمسة": 5,
        "ست": 6, "ستة": 6, "سبع": 7, "سبعة": 7, "ثمان": 8, "ثماني": 8, "ثمانية": 8,
        "تسع": 9, "تسعة": 9, "عشر": 10, "عشرة": 10,
    }
)
TEEN_TEN = _norm_set(["عشر", "عشرة"])
TEEN_ONE = _norm_set(["أحد", "إحدى"])
TENS = _norm_map(
    {
        "عشرون": 20, "عشرين": 20, "ثلاثون": 30, "ثلاثين": 30, "أربعون": 40, "أربعين": 40,
        "خمسون": 50, "خمسين": 50, "ستون": 60, "ستين": 60, "سبعون": 70, "سبعين": 70,
        "ثمانون": 80, "ثمانين": 80, "تسعون": 90, "تسعين": 90,
    }
)
HUNDREDS = _norm_map(
    {
        "مائة": 100, "مئة": 100, "مائتان": 200, "مائتين": 200, "مئتان": 200, "مئتين": 200,
        "ثلاثمائة": 300, "ثلاثمئة": 300, "أربعمائة": 400, "أربعمئة": 400,
        "خمسمائة": 500, "خمسمئة": 500, "ستمائة": 600, "ستمئة": 600,
        "سبعمائة": 700, "سبعمئة": 700, "ثمانمائة": 800, "ثمانمئة": 800, "ثمانيمائة": 800,
        "تسعمائة": 900, "تسعمئة": 900,
    }
)
HUNDRED_WORD = _norm_set(["مائة", "مئة"])
THOUSAND_ONE = _norm_set(["ألف", "ألفا"])
THOUSAND_TWO = _norm_set(["ألفان", "ألفين"])
THOUSAND_MANY = _norm_set(["آلاف"])
MILLION_ONE = _norm_set(["مليون", "مليونا"])
MILLION_TWO = _norm_set(["مليونان", "مليونين"])
MILLION_MANY = _norm_set(["ملايين"])
_NUMBER_WORDS = (
    set(UNITS) | set(TENS) | set(HUNDREDS) | THOUSAND_ONE | THOUSAND_TWO | MILLION_ONE | MILLION_TWO
)

# Duration units -> (class, factor). Weeks become days and years become months,
# so "أسبوعين" and "14 يوماً" compare equal; "90 يوماً" and "3 أشهر" do not.
DURATION_UNITS = _norm_map(
    {
        "يوم": ("day", 1), "يوما": ("day", 1), "أيام": ("day", 1), "أياما": ("day", 1),
        "أسبوع": ("day", 7), "أسبوعا": ("day", 7), "أسابيع": ("day", 7),
        "شهر": ("month", 1), "شهرا": ("month", 1), "أشهر": ("month", 1), "شهور": ("month", 1),
        "سنة": ("month", 12), "سنوات": ("month", 12), "سنين": ("month", 12),
        "عام": ("month", 12), "عاما": ("month", 12), "أعوام": ("month", 12),
        "ساعة": ("hour", 1), "ساعات": ("hour", 1),
        "دقيقة": ("hour", 1 / 60), "دقائق": ("hour", 1 / 60),
    }
)
DUAL_UNITS = _norm_map(
    {
        "يومين": ("day", 2), "يومان": ("day", 2),
        "أسبوعين": ("day", 14), "أسبوعان": ("day", 14),
        "شهرين": ("month", 2), "شهران": ("month", 2),
        "سنتين": ("month", 24), "سنتان": ("month", 24), "عامين": ("month", 24), "عامان": ("month", 24),
        "ساعتين": ("hour", 2), "ساعتان": ("hour", 2),
        "دقيقتين": ("hour", 2 / 60), "دقيقتان": ("hour", 2 / 60),
    }
)
CURRENCIES = _norm_map(
    {
        "ريال": "SAR", "ريالا": "SAR", "ريالات": "SAR", "ر.س": "SAR", "رس": "SAR", "sar": "SAR", "sr": "SAR",
        "هللة": "HALALA", "هللات": "HALALA",
        "دولار": "USD", "دولارا": "USD", "دولارات": "USD", "usd": "USD", "$": "USD",
        "درهم": "AED", "دراهم": "AED", "دينار": "DINAR", "دنانير": "DINAR",
        "جنيه": "EGP", "جنيها": "EGP", "يورو": "EUR",
    }
)
PERCENT_WORDS = _norm_set(["%", "بالمئة", "بالمائة", "بالمية"])
PERCENT_PHRASES = _phrases([("في المئة", True), ("في المائة", True)])

GREGORIAN = {
    "يناير": 1, "كانون الثاني": 1, "فبراير": 2, "شباط": 2, "مارس": 3, "آذار": 3,
    "أبريل": 4, "ابريل": 4, "إبريل": 4, "نيسان": 4, "مايو": 5, "أيار": 5,
    "يونيو": 6, "يونيه": 6, "حزيران": 6, "يوليو": 7, "يوليه": 7, "تموز": 7,
    "أغسطس": 8, "آب": 8, "سبتمبر": 9, "أيلول": 9, "أكتوبر": 10, "تشرين الأول": 10,
    "نوفمبر": 11, "تشرين الثاني": 11, "ديسمبر": 12, "كانون الأول": 12,
}
HIJRI = {
    "محرم": 1, "صفر": 2, "ربيع الأول": 3, "ربيع الآخر": 4, "ربيع الثاني": 4,
    "جمادى الأولى": 5, "جمادى الآخرة": 6, "جمادى الثانية": 6, "رجب": 7, "شعبان": 8,
    "رمضان": 9, "شوال": 10, "ذو القعدة": 11, "ذي القعدة": 11, "ذو الحجة": 12, "ذي الحجة": 12,
}
MONTHS = _phrases([(k, ("gregorian", v)) for k, v in GREGORIAN.items()] + [(k, ("hijri", v)) for k, v in HIJRI.items()])
# Single words that are also ordinary words ("صفر" = zero, "آب" = father): only
# read as months next to a day number or after "شهر".
AMBIGUOUS_MONTHS = _norm_set(["صفر", "آب"])
MONTH_WORD = _norm_set(["شهر"])
_DAY_MONTH_GLUE = _norm_set(["من", "شهر"])

WEEKDAYS = _norm_map(
    {
        "الأحد": 0, "الاثنين": 1, "الإثنين": 1, "الثلاثاء": 2, "الأربعاء": 3,
        "الخميس": 4, "الجمعة": 5, "السبت": 6,
    }
)

HOUR_WORDS = _phrases(
    [
        ("الحادية عشرة", 11), ("الثانية عشرة", 12),
        ("الواحدة", 1), ("الثانية", 2), ("الثالثة", 3), ("الرابعة", 4), ("الخامسة", 5),
        ("السادسة", 6), ("السابعة", 7), ("الثامنة", 8), ("التاسعة", 9), ("العاشرة", 10),
    ]
)
MINUTE_WORDS = _phrases([("والنصف", 30), ("والربع", 15), ("والثلث", 20), ("إلا ربعا", -15), ("إلا ربع", -15)])
PERIODS = _norm_map(
    {
        "صباحا": "am", "صباح": "am", "الصباح": "am", "ص": "am", "فجرا": "am", "فجر": "am", "الفجر": "am",
        "مساء": "pm", "مساءا": "pm", "المساء": "pm", "عصرا": "pm", "عصر": "pm", "العصر": "pm",
        "ظهرا": "noon", "ظهر": "noon", "الظهر": "noon",
        "ليلا": "night", "ليل": "night", "الليل": "night",
    }
)
HOUR_INTRO = _norm_set(["الساعة"])

# The word that anchors a date, time or duration, read just before it.
RELATIONS = _phrases(
    [
        ("بحد أقصى", "by"), ("موعد أقصاه", "by"), ("لا يتجاوز", "by"), ("لا تتجاوز", "by"),
        ("آخر موعد", "by"), ("أقصاه", "by"), ("قبل", "by"), ("قبيل", "by"), ("حتى", "by"),
        ("لغاية", "by"), ("إلى", "by"), ("نهاية", "by"),
        ("اعتبارا من", "from"), ("ابتداء من", "from"), ("بدءا من", "from"), ("بداية من", "from"),
        ("بعد", "from"), ("منذ", "from"), ("من", "from"),
        ("في غضون", "within"), ("غضون", "within"), ("خلال", "within"), ("ضمن", "within"),
        ("لمدة", "for"), ("مدة", "for"), ("طوال", "for"),
    ]
)
RELATION_CLASS = {"by": "deadline", "within": "deadline", "from": "start", "for": "span"}

# "المادة 12" and "المرسوم 12" share a number but cite different instruments.
LEGAL_REFS = _norm_map(
    {
        "المادة": "article", "مادة": "article", "البند": "clause", "بند": "clause",
        "الفقرة": "paragraph", "فقرة": "paragraph", "القرار": "decision", "قرار": "decision",
        "المرسوم": "decree", "مرسوم": "decree", "الأمر": "order", "التعميم": "circular", "تعميم": "circular",
    }
)
_NUMBER_WORD = _norm_set(["رقم"])

LABELS = {
    "money": "مبلغ", "percent": "نسبة", "duration": "مدة", "number": "رقم", "date": "تاريخ",
    "month": "شهر", "weekday": "يوم", "time": "وقت", "id": "رقم مرجعي", "phone": "رقم تواصل",
    "url": "رابط", "email": "بريد إلكتروني", "legal": "مرجع نظامي",
}
QUANTITY_KINDS = {"money", "percent", "duration", "number"}
ANCHORED_KINDS = {"date", "month", "weekday", "time", "duration"}

# --------------------------------------------------------------------------
# Facts
# --------------------------------------------------------------------------


@dataclass
class Fact:
    kind: str
    key: tuple
    text: str
    start: int
    end: int
    value: float | None = None
    unit: str | None = None
    relation: str | None = None
    ambiguous: bool = False

    @property
    def label(self) -> str:
        return LABELS[self.kind]

    def same_as(self, other: "Fact") -> bool:
        if self.kind != other.kind:
            return False
        if self.kind == "time" and (self.ambiguous or other.ambiguous):
            return self.key[1] % 720 == other.key[1] % 720
        return self.key == other.key

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "label": self.label,
            "text": self.text,
            "start": self.start,
            "end": self.end,
            "relation": self.relation,
        }


_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s،؛«»\"']+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:sa|com|net|org|gov|edu|io|me)\b(?:/[^\s،؛«»\"']*)?",
    re.IGNORECASE,
)
_NUMDATE_RE = re.compile(r"(?<![\d/.\-])(\d{1,4})([/\-.])(\d{1,2})\2(\d{1,4})(?![\d/.\-])")
_CODE_RE = re.compile(r"\b[A-Za-z]{1,8}[-/_]?\d{2,}[A-Za-z0-9/_-]*\b")
_PHONE_RE = re.compile(r"(?<![\d.])\+?\d[\d-]{5,}\d(?![\d.])")
_HHMM_RE = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")
_NUM_RE = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
_PHONE_START = ("05", "009", "+9", "9200", "800", "8001", "199", "966")


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _clean_value(v: float) -> float:
    return round(v, 4)


def _apply_period(hour: int, minute: int, period: str | None) -> int:
    if period == "am":
        hour = 0 if hour == 12 else hour
    elif period == "pm":
        hour = hour + 12 if hour < 12 else hour
    elif period == "noon":
        hour = hour + 12 if hour <= 6 else hour
    elif period == "night":
        hour = 0 if hour == 12 else (hour + 12 if hour >= 6 else hour)
    return (hour % 24) * 60 + minute


class _Extractor:
    def __init__(self, text: str):
        self.text = text
        self.s = prepare(text)
        self.taken = [False] * len(self.s)
        self.facts: list[Fact] = []
        self.tokens: list[Token] = []
        self.used: list[bool] = []

    # -- helpers -----------------------------------------------------------
    def _free(self, start: int, end: int) -> bool:
        return not any(self.taken[start:end])

    def _take(self, start: int, end: int):
        for k in range(start, end):
            self.taken[k] = True

    def _add(self, kind, key, start, end, **kw) -> Fact:
        fact = Fact(kind, key, self.text[start:end], start, end, **kw)
        self.facts.append(fact)
        self._take(start, end)
        return fact

    def _add_tokens(self, kind, key, i, j, **kw) -> Fact:
        """Fact spanning tokens i..j (inclusive)."""
        for k in range(i, j + 1):
            self.used[k] = True
        return self._add(kind, key, self.tokens[i].start, self.tokens[j].end, **kw)

    def _period_at(self, k: int) -> tuple[str | None, int]:
        if k < len(self.tokens) and not self.used[k]:
            p = _token_is(self.tokens[k], set(PERIODS))
            if p:
                return PERIODS[p], 1
        return None, 0

    def _minutes_at(self, k: int) -> tuple[int, int]:
        if k < len(self.tokens) and not self.used[k]:
            hit = _phrase_at(self.tokens, k, MINUTE_WORDS)
            if hit:
                return hit
        return 0, 0

    # -- passes --------------------------------------------------------------
    def regex_pass(self):
        s = self.s
        for m in _EMAIL_RE.finditer(s):
            self._add("email", ("email", m.group().lower()), m.start(), m.end())
        for m in _URL_RE.finditer(s):
            if self._free(m.start(), m.end()):
                url = m.group().rstrip(".,").lower()
                self._add("url", ("url", url), m.start(), m.start() + len(url))
        for m in _NUMDATE_RE.finditer(s):
            if self._free(m.start(), m.end()):
                parts = (int(m.group(1)), int(m.group(3)), int(m.group(4)))
                self._add("date", ("date", "numeric") + parts, m.start(), m.end())
        for m in _CODE_RE.finditer(s):
            if self._free(m.start(), m.end()):
                self._add("id", ("id", m.group().upper()), m.start(), m.end())
        for m in _PHONE_RE.finditer(s):
            digits = re.sub(r"\D", "", m.group())
            if len(digits) >= 7 and self._free(m.start(), m.end()):
                kind = "phone" if m.group().startswith(_PHONE_START) else "id"
                self._add(kind, (kind, digits), m.start(), m.end())

    def tokenize(self):
        self.tokens = tokenize(self.s)
        self.used = [not self._free(t.start, t.end) for t in self.tokens]

    def clock_pass(self):
        toks = self.tokens
        for i, t in enumerate(toks):
            if self.used[i]:
                continue
            m = _HHMM_RE.fullmatch(t.text)
            if not m:
                continue
            period, n = self._period_at(i + 1)
            minutes = _apply_period(int(m.group(1)), int(m.group(2)), period)
            ambiguous = period is None and int(m.group(1)) <= 12
            self._add_tokens("time", ("time", minutes), i, i + n, ambiguous=ambiguous)

    def time_pass(self):
        toks, n = self.tokens, len(self.tokens)
        for i in range(n):
            if self.used[i]:
                continue
            intro = _token_is(toks[i], HOUR_INTRO) is not None
            j = i + 1 if intro else i
            if j >= n or self.used[j]:
                continue
            hour, width = None, 0
            hit = _phrase_at(toks, j, HOUR_WORDS)
            if hit:
                hour, width = hit
            elif re.fullmatch(r"\d{1,2}", toks[j].text) and (
                1 <= int(toks[j].text) <= 12 or (intro and int(toks[j].text) <= 24)
            ):
                hour, width = int(toks[j].text), 1
            if hour is None:
                continue
            minute, mw = self._minutes_at(j + width)
            period, pw = self._period_at(j + width + mw)
            if not intro and period is None:
                continue  # a bare number or ordinal is not a time
            if minute < 0:
                hour, minute = (hour - 1) % 12 or 12, 60 + minute
            minutes = _apply_period(hour, minute, period)
            last = j + width + mw + pw - 1
            self._add_tokens("time", ("time", minutes), i, last, ambiguous=period is None)

    def date_pass(self):
        toks, n = self.tokens, len(self.tokens)
        for i in range(n):
            if self.used[i]:
                continue
            t = toks[i]
            if re.fullmatch(r"\d{1,2}", t.text) and 1 <= int(t.text) <= 31:
                j = i + 1
                while j < n and not self.used[j] and _token_is(toks[j], _DAY_MONTH_GLUE):
                    j += 1
                if j < n and not self.used[j]:
                    hit = _phrase_at(toks, j, MONTHS)
                    if hit:
                        (cal, month), width = hit
                        self._add_tokens("date", ("date", cal, month, int(t.text)), i, j + width - 1)
                        continue
            hit = _phrase_at(toks, i, MONTHS)
            if hit:
                (cal, month), width = hit
                after_month_word = i > 0 and _token_is(toks[i - 1], MONTH_WORD) is not None
                if width == 1 and _token_is(t, AMBIGUOUS_MONTHS) and not after_month_word:
                    continue
                self._add_tokens("month", ("month", cal, month), i, i + width - 1)

    def legal_pass(self):
        toks, n = self.tokens, len(self.tokens)
        for i in range(n - 1):
            if self.used[i]:
                continue
            ref = _token_is(toks[i], set(LEGAL_REFS))
            if not ref:
                continue
            j = i + 1
            if j < n and _token_is(toks[j], _NUMBER_WORD):
                j += 1
            if j < n and not self.used[j] and re.fullmatch(r"\d+", toks[j].text):
                self._add_tokens("legal", ("legal", LEGAL_REFS[ref], int(toks[j].text)), i, j)

    def weekday_pass(self):
        for i, t in enumerate(self.tokens):
            if self.used[i]:
                continue
            day = _token_is(t, set(WEEKDAYS))
            if day:
                self._add_tokens("weekday", ("weekday", WEEKDAYS[day]), i, i)

    def _unit_at(self, j: int, value: float):
        """Unit right after a number at token j. Returns (kind, key, unit, n_tokens)."""
        toks, n = self.tokens, len(self.tokens)
        if j < n and not self.used[j]:
            t = toks[j]
            cur = _token_is(t, set(CURRENCIES)) or (t.lw if t.lw in CURRENCIES else None)
            if cur:
                code = CURRENCIES[cur]
                return "money", ("money", code, _clean_value(value)), code, 1
            if _token_is(t, PERCENT_WORDS):
                return "percent", ("percent", _clean_value(value)), "%", 1
            hit = _phrase_at(toks, j, PERCENT_PHRASES)
            if hit:
                return "percent", ("percent", _clean_value(value)), "%", hit[1]
            dur = _token_is(t, set(DURATION_UNITS))
            if dur:
                cls, factor = DURATION_UNITS[dur]
                return "duration", ("duration", cls, _clean_value(value * factor)), cls, 1
        return "number", ("number", _clean_value(value)), None, 0

    def _number_words_at(self, i: int):
        """Parse a run of Arabic number words starting at token i -> (value, next_index)."""
        toks, n = self.tokens, len(self.tokens)
        total, current, j, matched = 0, 0, i, False
        while j < n and not self.used[j]:
            lw = toks[j].lw
            if j == i:
                cands = list(variants(lw))
            elif lw.startswith("و") and len(lw) > 2:
                cands = [lw[1:]]
            else:
                cands = [lw]
            word = next((c for c in cands if c in _NUMBER_WORDS or c in TEEN_ONE or c in THOUSAND_MANY or c in MILLION_MANY), None)
            if word is None:
                break
            nxt = toks[j + 1].lw if j + 1 < n and not self.used[j + 1] else None
            if word in TEEN_ONE:
                if nxt in TEEN_TEN:
                    current += 11
                    j += 2
                    matched = True
                    continue
                break
            if word in UNITS:
                if nxt in TEEN_TEN and UNITS[word] < 10:
                    current += UNITS[word] + 10
                    j += 2
                elif nxt in HUNDRED_WORD:
                    current += UNITS[word] * 100
                    j += 2
                else:
                    current += UNITS[word]
                    j += 1
                matched = True
                continue
            if word in TENS:
                current += TENS[word]
            elif word in HUNDREDS:
                current += HUNDREDS[word]
            elif word in THOUSAND_ONE:
                total += (current or 1) * 1000
                current = 0
            elif word in THOUSAND_TWO:
                total += 2000
            elif word in THOUSAND_MANY:
                if not current:
                    break
                total += current * 1000
                current = 0
            elif word in MILLION_ONE:
                total += (current or 1) * 1_000_000
                current = 0
            elif word in MILLION_TWO:
                total += 2_000_000
            elif word in MILLION_MANY:
                if not current:
                    break
                total += current * 1_000_000
                current = 0
            j += 1
            matched = True
        value = total + current
        if matched and value > 0:
            return value, j
        return None

    def quantity_pass(self):
        toks, n = self.tokens, len(self.tokens)
        i = 0
        while i < n:
            if self.used[i]:
                i += 1
                continue
            t = toks[i]
            dual = _token_is(t, set(DUAL_UNITS))
            if dual:
                cls, value = DUAL_UNITS[dual]
                self._add_tokens("duration", ("duration", cls, _clean_value(value)), i, i, unit=cls, value=value)
                i += 1
                continue
            m = _NUM_RE.search(t.text)
            if m:
                value = _num(m.group())
                j = i + 1
                # "500 ألف ريال"
                if j < n and not self.used[j] and _token_is(toks[j], THOUSAND_ONE | THOUSAND_MANY):
                    value *= 1000
                    j += 1
                elif j < n and not self.used[j] and _token_is(toks[j], MILLION_ONE | MILLION_MANY):
                    value *= 1_000_000
                    j += 1
                if "%" in t.text:
                    kind, key, unit, w = "percent", ("percent", _clean_value(value)), "%", 0
                else:
                    kind, key, unit, w = self._unit_at(j, value)
                last = j + w - 1 if w else j - 1
                self._add_tokens(kind, key, i, last, unit=unit, value=value)
                i = last + 1
                continue
            parsed = self._number_words_at(i)
            if parsed:
                value, j = parsed
                kind, key, unit, w = self._unit_at(j, value)
                last = j + w - 1 if w else j - 1
                self._add_tokens(kind, key, i, last, unit=unit, value=value)
                i = last + 1
                continue
            i += 1

    def relation_pass(self):
        index_of = {t.start: k for k, t in enumerate(self.tokens)}
        for fact in self.facts:
            if fact.kind not in ANCHORED_KINDS:
                continue
            first = index_of.get(fact.start)
            if first is None:
                continue
            for k in range(first - 1, max(-1, first - 5), -1):
                hit = _phrase_ending_at(self.tokens, k, RELATIONS)
                if hit:
                    fact.relation = hit[0]
                    break

    def run(self) -> list[Fact]:
        self.regex_pass()
        self.tokenize()
        self.clock_pass()
        self.time_pass()
        self.date_pass()
        self.legal_pass()
        self.weekday_pass()
        self.quantity_pass()
        self.relation_pass()
        return sorted(self.facts, key=lambda f: f.start)


def extract_facts(text: str) -> list[Fact]:
    """All typed facts in `text`, in reading order."""
    if not text:
        return []
    return _Extractor(text).run()


# --------------------------------------------------------------------------
# Meaning markers (negation, conditions, obligation, ...)
# --------------------------------------------------------------------------

MARKERS = {
    "negation": _phrases(
        [(w, "negation") for w in [
            "لا", "لن", "لم", "ليس", "ليست", "لست", "غير", "عدم", "دون", "بدون",
            "ممنوع", "يمنع", "تمنع", "يحظر", "تحظر", "محظور", "لا يجوز", "لا يحق",
        ]]
    ),
    "condition": _phrases(
        [(w, "condition") for w in [
            "إذا", "في حال", "في حالة", "شرط", "بشرط", "شريطة", "إلا", "باستثناء", "استثناء",
            "يستثنى", "تستثنى", "مستثنى", "مستثناة", "ما عدا", "عدا", "سوى", "ما لم", "لو", "متى",
        ]]
    ),
    "bound_min": _phrases(
        [(w, "bound") for w in ["على الأقل", "كحد أدنى", "لا يقل عن", "لا تقل عن", "فأكثر", "أو أكثر"]]
    ),
    "bound_max": _phrases(
        [(w, "bound") for w in [
            "على الأكثر", "كحد أقصى", "بحد أقصى", "لا يزيد عن", "لا تزيد عن", "لا يتجاوز", "لا تتجاوز", "فأقل", "أو أقل",
        ]]
    ),
    "proviso": _phrases([("على أن", "proviso"), ("علي أن", "proviso")]),
    "restriction": _phrases([(w, "restriction") for w in ["فقط", "حصرا", "وحده", "وحدها"]]),
    # "full refund" vs "refund", "partial closure" vs "closure"
    "scope_full": _phrases([(w, "scope") for w in ["كامل", "كاملا", "كاملة", "بالكامل", "كليا", "كلي", "كلية"]]),
    "scope_partial": _phrases([(w, "scope") for w in ["جزئيا", "جزئي", "جزئية", "جزء", "الجزء"]]),
    "obligation": _phrases(
        [(w, "obligation") for w in [
            "يجب", "تجب", "يتعين", "يتوجب", "يلزم", "تلزم", "لازم", "ملزم", "ملزمة", "ملزمون", "ملزمين",
            "إلزامي", "إلزامية", "ضرورة", "ضروري", "عليك", "عليكم", "عليه", "عليها", "عليهم", "عليكن",
            "مطلوب", "يطلب", "يشترط", "يستوجب", "يلتزم", "تلتزم", "ملتزم", "يطالب", "تطالب", "مطالب",
            # Imperatives are the natural plain-language form of "you must ...".
            # Ambiguous forms ("حدّث" = event, "حوّل" = about) are left out.
            "ادفع", "سدد", "جدد", "احضر", "أرفق", "راجع", "بادر", "احرص", "اتصل", "التزم",
            "احتفظ", "تأكد", "أكمل", "ابدأ", "انتبه", "اكتب", "أرسل", "قم", "تقدم", "قدم",
        ]]
    ),
    "permission": _phrases(
        [(w, "permission") for w in [
            "يحق", "يجوز", "يسمح", "تسمح", "مسموح", "يمكن", "يمكنك", "يمكنكم", "يمكنه", "يمكنها", "يمكنهم",
            "بإمكان", "بإمكانك", "بإمكانكم", "له الحق", "لك الحق", "اختياري",
        ]]
    ),
    # Not "ممكن" alone: "في أقرب وقت ممكن" means "as soon as possible".
    "hedge": _phrases([(w, "hedge") for w in ["ربما", "يحتمل", "محتمل", "من الممكن", "احتمال"]]),
    # Exception words carry an implicit negation ("وإلا" = "if not, then ...").
    "except": _phrases(
        [(w, "except") for w in ["إلا", "باستثناء", "استثناء", "يستثنى", "ما عدا", "عدا", "سوى", "ما لم"]]
    ),
    # Deliberately narrow: words like "حجز" (booking) or "إلغاء" (cancelling)
    # are everyday tourism vocabulary, not penalties.
    "penalty": _phrases(
        [(w, "penalty") for w in [
            "غرامة", "غرامات", "عقوبة", "عقوبات", "مخالفة", "مخالفات", "جزاء", "إيقاف", "حرمان", "مصادرة",
        ]]
    ),
}
_IMPERFECT = re.compile(r"^[يتنا]")
_NOT_OBLIGATION_BEFORE = {loose("بناء"), loose("وبناء")}  # "بناءً عليه" = "accordingly"


_CONDITION_LEAD = _norm_set(["إذا", "إن", "لو", "متى", "ما", "فإن", "وإن"])


def find_markers(text: str) -> dict[str, list[tuple[str, int, int]]]:
    """Which meaning markers appear in the text, with the words that triggered them.

    "neg_in_condition" lists negations inside an "if not" clause ("إذا لم تدفع"),
    which is how a plain rewrite usually expresses "وإلا" (otherwise).
    """
    tokens = tokenize(prepare(text))
    found: dict[str, list[tuple[str, int, int]]] = {k: [] for k in list(MARKERS) + ["neg_in_condition"]}
    for i, t in enumerate(tokens):
        for group, phrases in MARKERS.items():
            hit = _phrase_at(tokens, i, phrases)
            if hit:
                if group == "obligation" and i > 0 and tokens[i - 1].lw in _NOT_OBLIGATION_BEFORE:
                    continue
                end = tokens[i + hit[1] - 1].end
                found[group].append((text[t.start:end], t.start, end))
                if group == "negation" and any(
                    _token_is(tokens[k], _CONDITION_LEAD) for k in range(max(0, i - 2), i)
                ):
                    found["neg_in_condition"].append((text[t.start:end], t.start, end))
        # "قد" + imperfect verb = "may"; "قد" + past ("قد تم") is emphasis, not doubt.
        if t.lw in ("قد", "وقد") and i + 1 < len(tokens):
            nxt = tokens[i + 1].lw
            if nxt not in ("تم", "تمت") and _IMPERFECT.match(nxt):
                found["hedge"].append((text[t.start:tokens[i + 1].end], t.start, tokens[i + 1].end))
    return found


EVENT_RELATIONS = _phrases(
    [
        ("قبل", "by"), ("حتى", "by"), ("لغاية", "by"), ("خلال", "within"),
        ("بعد", "from"), ("منذ", "from"), ("اعتبارا من", "from"), ("ابتداء من", "from"),
    ]
)
_EVENT_WORDS = [
    "انتهاء", "نهاية", "بدء", "بداية", "موعد", "مرور", "انقضاء", "صدور", "استلام", "تسليم",
    "افتتاح", "إغلاق", "حلول", "انطلاق", "وصول", "تاريخ",
]
EVENT_NOUNS = _norm_set(_EVENT_WORDS + ["ال" + w for w in _EVENT_WORDS])
# Synonyms a rewrite may swap freely: "قبل انتهاء مدته" -> "قبل نهاية مدته".
_EVENT_CANON = {
    **{loose(w): "end" for w in ("انتهاء", "نهاية", "انقضاء", "إغلاق")},
    **{loose(w): "start" for w in ("بدء", "بداية", "انطلاق", "افتتاح")},
}
_DEMONSTRATIVES = _norm_set(["هذا", "هذه", "ذلك", "تلك"])


def find_events(text: str) -> list[tuple[str, str, str, int, int]]:
    """Direction words attached to an event rather than a number.

    "قبل انتهاء صلاحيتها", "بعد بدء الأعمال", "قبل هذا الموعد" -> (relation,
    event, surface, start, end). "Pay before this date" and "pay after this
    date" contain no number to compare, but the event lets the gate compare
    the direction.
    """
    tokens = tokenize(prepare(text))
    out = []
    for i in range(len(tokens)):
        hit = _phrase_at(tokens, i, EVENT_RELATIONS)
        if not hit:
            continue
        rel, n = hit
        j = i + n
        if j < len(tokens) and tokens[j].lw in _DEMONSTRATIVES:
            j += 1
        if j < len(tokens):
            noun = _token_is(tokens[j], EVENT_NOUNS)
            if noun:
                stem = _stem(noun)
                event = _EVENT_CANON.get(stem, stem)
                out.append((rel, event, text[tokens[i].start:tokens[j].end], tokens[i].start, tokens[j].end))
    return out


# A reply that stops on one of these words was cut off mid-phrase.
DANGLING = _norm_set(
    ["في", "من", "على", "إلى", "عن", "مع", "داخل", "خارج", "بين", "عند", "قبل", "بعد", "حتى", "خلال", "و", "أو", "ثم", "بأن", "أن", "التي", "الذي"]
)


def ends_mid_phrase(text: str) -> bool:
    tokens = tokenize(prepare(text))
    return bool(tokens) and tokens[-1].lw in DANGLING


_DATE_WORD = loose("تاريخ")
_PRONOUN_SUFFIXES = tuple(loose(s) for s in ("هما", "ها", "هم", "كم", "كن"))


def _stem(lw: str) -> str:
    if lw.startswith("ال") and len(lw) > 4:
        lw = lw[2:]
    for s in _PRONOUN_SUFFIXES:
        if lw.endswith(s) and len(lw) - len(s) >= 3:
            return lw[: -len(s)]
    return lw


def find_anchors(text: str) -> list[tuple[str, str, int, int]]:
    """Events a deadline is counted from: "من تاريخ الإصدار" -> ("اصدار", ...).

    A rewrite that keeps "خلال 7 أيام" but drops "من تاريخ الإصدار" no longer
    says when the clock starts.
    """
    tokens = tokenize(prepare(text))
    out = []
    for i, t in enumerate(tokens[:-1]):
        if _DATE_WORD in variants(t.lw):
            nxt = tokens[i + 1]
            if re.search(r"\d", nxt.text) or _phrase_at(tokens, i + 1, MONTHS):
                continue
            out.append((_stem(nxt.lw), text[t.start:nxt.end], t.start, nxt.end))
    return out


# --------------------------------------------------------------------------
# Script statistics
# --------------------------------------------------------------------------

_ARABIC_LETTER = re.compile(r"[ء-يٱ-ۓۺ-ۿ]")
_LATIN_LETTER = re.compile(r"[A-Za-z]")
FOREIGN_SCRIPT = re.compile(
    "[Ͱ-ϿЀ-ӿ֐-׿ऀ-ॿ฀-๿"
    "぀-ヿ㐀-䶿一-鿿가-힯豈-﫿]"
)


def script_stats(text: str) -> dict:
    arabic = len(_ARABIC_LETTER.findall(text))
    latin = len(_LATIN_LETTER.findall(text))
    foreign = FOREIGN_SCRIPT.findall(text)
    letters = arabic + latin + len(foreign)
    words = [t for t in tokenize(prepare(text)) if _ARABIC_LETTER.search(t.text)]
    return {
        "arabic_letters": arabic,
        "latin_letters": latin,
        "foreign_chars": "".join(dict.fromkeys(foreign)),
        "arabic_ratio": arabic / letters if letters else 0.0,
        "arabic_words": len(words),
    }
