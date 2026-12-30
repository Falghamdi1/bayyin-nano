# FROZEN BASELINE: the gate used in notebooks/arabic_simplifier_s2.ipynb (produced the "6/10")
# Copied verbatim from that notebook so the evaluation can compare against it.
# Do not edit. The live gate is src/gate.py.
import re

EASTERN_TO_WESTERN = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')

# Map Arabic written numbers to digit strings to prevent false alerts on text-spelled numbers
ARABIC_WORDS_TO_NUMBERS = {
    'واحد': '1', 'واحدة': '1', 'أحد': '1',
    'اثنان': '2', 'اثنين': '2', 'ثاني': '2',
    'ثلاثة': '3', 'ثلاث': '3', 'ثالث': '3',
    'أربعة': '4', 'أربع': '4', 'رابع': '4',
    'خمسة': '5', 'خمس': '5', 'خامس': '5',
    'ستة': '6', 'ست': '6', 'سادس': '6',
    'سبعة': '7', 'سبع': '7', 'سابع': '7',
    'ثمانية': '8', 'ثمان': '8', 'ثامن': '8',
    'تسعة': '9', 'تسع': '9', 'تاسع': '9',
    'عشرة': '10', 'عشر': '10', 'عاشر': '10'
}

def extract_numbers(text: str) -> set:
    """Normalize Eastern Arabic digits and map common written numbers to digits before comparison."""
    normalized = text.translate(EASTERN_TO_WESTERN).lower()
    found_digits = set(re.findall(r'[0-9]+', normalized))

    # Check for written number words
    words = re.findall(r'\w+', normalized)
    for word in words:
        if word in ARABIC_WORDS_TO_NUMBERS:
            found_digits.add(ARABIC_WORDS_TO_NUMBERS[word])

    return found_digits


def validate_preserved_facts(original: str, simplified: str) -> dict:
    original_numbers = extract_numbers(original)
    simplified_numbers = extract_numbers(simplified)
    missing = original_numbers - simplified_numbers

    return {
        "original_numbers": sorted(original_numbers),
        "simplified_numbers": sorted(simplified_numbers),
        "missing_numbers": sorted(missing),
        "passed": len(missing) == 0,
    }

# Self-tests validation
assert validate_preserved_facts(
    "الرسوم ثلاثة آلاف خلال 3 أيام", "الرسوم 3000 خلال 3 أيام"
)["passed"], "Self-test failed - Word conversion support test"

