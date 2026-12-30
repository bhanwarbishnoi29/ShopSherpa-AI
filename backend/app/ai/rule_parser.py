"""Turn a shopping request into filters with plain rules. Works without any AI service.

Understands English, Hindi and mixed text such as "750 watt ka mixer 4000 ke andar".
The category words and attribute units come from the category table, not from this file.
"""
import re
from datetime import date

from app.ai.dates import find_date
from app.models import Category
from app.schemas.search import AttributeFilter, SearchFilters

_HINDI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUMBER = r"(\d[\d,]*(?:\.\d+)?)\s*(k\b|thousand\b|hazaa?r\b|हज़ार|हजार|lakhs?\b|लाख)?"
_MULTIPLIER = {"k": 1e3, "thousand": 1e3, "hazar": 1e3, "hazaar": 1e3, "हज़ार": 1e3, "हजार": 1e3,
               "lakh": 1e5, "lakhs": 1e5, "लाख": 1e5}
_CURRENCY = r"(?:₹|rs\.?|inr)?\s*"
_BUDGET = [
    rf"(?:under|below|within|less than|upto|up to|max(?:imum)?|budget(?: of| is)?)\s*{_CURRENCY}{_NUMBER}",
    rf"{_CURRENCY}(?!\d{{6}}(?!\d)){_NUMBER}\s*(?:rupees|rupaye|rupay|rs|रुपये|रुपए)?\s*(?:se kam|ke andar|ke under|tak|से कम|के अंदर|के अन्दर|तक)",
    rf"₹\s*{_NUMBER}",
]
_QUANTITY = r"(?<![\d.])(\d{1,6})\s*(?:units?|pieces?|pcs|nos|qty|पीस)(?![a-z])"
_UNITS = {"W": r"w|watts?|वाट|वॉट", "L": r"l|lit(?:re|er)s?|लीटर", "GB": r"gb", "inch": r"inch(?:es)?|इंच|\"",
          "mAh": r"mah", "jars": r"jars?", "ft": r"ft|feet|foot|फुट", "hours": r"h|hours?|घंटे", "kg": r"kgs?|kilo|किलो"}
_STOP_WORDS = set(
    "a an the i me my we for with and or of to in on at by is are want need find show get buy looking please some good "
    "best cheap cheapest before until from about around maximum minimum least only also my home house kitchen "
    "delivered delivery deliver pin pincode code under below within price budget rupees rs inr new "
    "mujhe chahiye chaiye ka ke ki ko se kam tak andar wala wali dikhao ek hai mein kharidna mere liye accha sasta "
    "मुझे चाहिए का के की को से कम तक अंदर एक है में वाला वाली दिखाओ रुपये पिन कोड पर".split())


_MARK = "\x00"  # stands where the category word was


def _amount(number: str, word: str | None) -> float:
    return float(number.replace(",", "")) * _MULTIPLIER.get(word or "", 1)


def find_category(text: str, categories: list[Category]) -> tuple[Category | None, str]:
    """The longest matching synonym wins, so 'air fryer' is preferred to 'fryer'."""
    best = None
    for category in categories:
        for word in [category.name, category.slug.replace("_", " "), *category.synonyms]:
            match = re.search(rf"(?:^|(?<=[\s,.;:])){re.escape(word.lower())}(?:s|es)?(?=$|[\s,.;:!?])", text)
            if match and (best is None or len(word) > len(best[1])):
                best = (category, word, match)
    if best is None:
        return None, text
    return best[0], f"{text[:best[2].start()]} {_MARK} {text[best[2].end():]}"


def _take(pattern: str, text: str) -> tuple[re.Match | None, str]:
    """Find a pattern and cut it out of the text, so later steps do not read it again."""
    match = re.search(pattern, text)
    return match, (text[:match.start()] + " " + text[match.end():]) if match else text


def parse(text: str, categories: list[Category], today: date, brands: list[str] = ()) -> SearchFilters:
    rest = text.lower().translate(_HINDI_DIGITS)
    pin, rest = _take(r"(?:\bto|pin\s*code|pin|पिन कोड|पिन)\s*:?\s*([1-9]\d{5})(?!\d)", rest)
    deliver_by, rest = find_date(rest, today)
    if deliver_by and deliver_by < today:
        deliver_by = None
    budget = None
    for pattern in _BUDGET:
        match, shorter = _take(pattern, rest)
        if match:
            budget, rest = _amount(match[1], match[2]) or None, shorter
            break
    if pin is None:
        pin, rest = _take(r"(?<!\d)([1-9]\d{5})(?!\d)", rest)

    match, rest = _take(_QUANTITY, rest)
    quantity = max(int(match[1]), 1) if match else 1
    keywords = [b for b in brands if re.search(rf"(?<!\w){re.escape(b.lower())}(?!\w)", rest)]
    for brand in keywords:
        _, rest = _take(rf"(?<!\w){re.escape(brand.lower())}(?!\w)", rest)

    category, rest = find_category(rest, categories)
    attributes = []
    if category:
        attributes, rest = find_attributes(rest, category)
        match = re.search(rf"(?:^|\b(?:need|want|buy|order|purchase|get|find|for))\s*(\d{{1,6}})\s*{_MARK}", rest)
        if quantity == 1 and match:  # "500 LED battens"
            quantity = max(int(match[1]), 1)
            rest = rest[:match.start(1)] + rest[match.end(1):]
        keywords += re.findall(r"(?<![\d.])\d{3,4}(?![\d.])", rest)  # "mixer 750": a number is often part of the name
    words = [w for w in re.findall(r"[^\W\d_][\w\u0900-\u097f-]*", rest) if len(w) > 2 and w not in _STOP_WORDS]
    if not category:
        keywords, words = keywords + words, []
    return SearchFilters(category=category.slug if category else None, keywords=keywords[:5], attributes=attributes,
                         max_landed_cost=budget, quantity=quantity, deliver_to=pin[1] if pin else None,
                         deliver_by=deliver_by, unclear=list(dict.fromkeys(words))[:5])


def find_attributes(text: str, category: Category) -> tuple[list[AttributeFilter], str]:
    found = []
    for name, spec in category.attribute_schema.items():
        if spec["type"] == "number":
            unit = _UNITS.get(spec.get("unit"), re.escape(spec.get("unit") or spec["label"].lower()))
            match = re.search(rf"(at least|minimum|min|more than|above)?\s*(\d+(?:\.\d+)?)\s*-?\s*(?:{unit})(?![a-z])", text)
            if match:
                found.append(AttributeFilter(name=name, op=">=" if match[1] else "=", value=float(match[2])))
                text = text[:match.start()] + " " + text[match.end():]
        else:
            for option in spec.get("options", []):
                match = re.search(rf"(?<!\w){re.escape(option.lower())}(?!\w)", text)
                if match:
                    found.append(AttributeFilter(name=name, value=option))
                    text = text[:match.start()] + " " + text[match.end():]
                    break
    return found, text
