"""Text normalisation, sentence splitting, claim splitting and feature extraction."""
from __future__ import annotations

import re

STOPWORDS = set("""
a an the and or but if then else so than that this these those there here it its it's is are was were be been being
am do does did done have has had having can could may might must shall should will would you your yours we our ours
us they them their he she his her i me my mine of to in on at by for from with without into onto about as up down
out over under again further once also just very too only own same such any all each every both other some no nor
not please thanks thank hello hi
""".split())

# Small, hand-written synonym groups so common support paraphrases line up lexically.
SYNONYMS = {
    "refund": "refund", "refunds": "refund", "refunded": "refund", "reimburse": "refund", "reimbursed": "refund",
    "reimbursement": "refund", "money": "refund",
    "return": "return", "returns": "return", "returned": "return", "returning": "return", "send": "return",
    "sent": "return",
    "buy": "purchase", "bought": "purchase", "purchased": "purchase", "purchase": "purchase", "purchases": "purchase",
    "order": "order", "orders": "order", "ordered": "order",
    "cancel": "cancel", "cancelled": "cancel", "canceled": "cancel", "cancellation": "cancel", "cancellations": "cancel",
    "ship": "ship", "ships": "ship", "shipped": "ship", "shipping": "shipping", "delivery": "delivery",
    "delivered": "delivery", "deliver": "delivery",
    "receive": "receive", "received": "receive", "receives": "receive", "arrive": "receive",
    "arrives": "receive", "arrived": "receive",
    "cost": "cost", "costs": "cost", "charge": "fee", "charged": "fee", "charges": "fee", "fee": "fee", "fees": "fee",
    "price": "cost",
    "allow": "allow", "allowed": "allow", "permit": "allow", "permitted": "allow", "eligible": "eligible",
    "eligibility": "eligible", "qualify": "eligible",
    "customer": "customer", "customers": "customer", "user": "customer", "users": "customer", "you": "customer",
    "item": "item", "items": "item", "product": "item", "products": "item",
    "day": "day", "days": "day", "hour": "hour", "hours": "hour", "week": "week", "weeks": "week",
    "month": "month", "months": "month", "year": "year", "years": "year", "business": "business",
    "free": "free", "complimentary": "free",
    "within": "within", "inside": "within",
}

DAYS_PER = {"week": 7, "month": 30, "year": 365}

NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "fourteen": 14, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
    "forty-five": 45, "sixty": 60, "ninety": 90, "hundred": 100,
}

NEGATION = re.compile(
    r"\b(not|no|never|cannot|can't|can not|won't|will not|don't|do not|doesn't|does not|isn't|aren't|without|"
    r"unable|ineligible|excluded|exclude|excludes|prohibited|forbidden|non-refundable|nonrefundable|neither)\b",
    re.I,
)
# "no fee" / "free" express the *absence* of a charge; treat them as a fee amount of 0.
NO_CHARGE = re.compile(r"\b(no (?:\w+ )?(?:fee|fees|charge|charges|cost)|free of charge|at no (?:extra )?cost|free)\b", re.I)

UNIT_WORDS = "days?|hours?|weeks?|months?|years?|business days?|%|percent"
NUM_RE = re.compile(
    r"(?:(?P<cur>[$€£₹])\s?(?P<amt1>\d+(?:\.\d+)?))"
    r"|(?:(?P<amt2>\d+(?:\.\d+)?)\s?(?P<cur2>dollars|usd|euros|pounds|rupees|inr))"
    r"|(?:(?P<num>\d+(?:\.\d+)?|[a-z]+(?:-[a-z]+)?)[ -]?(?P<unit>" + UNIT_WORDS + r"))\b"
    r"|(?P<bare>\b\d+(?:\.\d+)?\b)",
    re.I,
)

RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:to|-|–)\s*(\d+(?:\.\d+)?)[ -]?(business days?|" + UNIT_WORDS + r")\b", re.I)


def split_sentences(text: str) -> list[str]:
    """Split on sentence-ending punctuation, newlines and bullet markers."""
    text = re.sub(r"(?m)^\s*(?:[-*•]|\d+[.)])\s+", "", text or "")
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])|\n+", text)
    return [p.strip() for p in parts if p and p.strip()]


CLAIM_BREAK = re.compile(
    r"(;|,?\s+(?:and|but|however|although|though|while|whereas)\s+|,\s*(?:also|additionally|plus|moreover)\s+)",
    re.I,
)
VERBISH = re.compile(
    r"\b(is|are|was|were|be|can|could|may|might|must|will|would|should|do|does|did|has|have|get|gets|receive|"
    r"receives|offer|offers|include|includes|charge|charges|cost|costs|allow|allows|apply|applies|qualify|qualifies|"
    r"need|needs|take|takes|ship|ships|arrive|arrives|refund|refunds|return|returns|accept|accepts|provide|provides|include)\b"
    r"|\w+(?:ed|ing)\b",
    re.I,
)

STARTS_WITH_VERB = re.compile(
    r"(?:include|includes|provide|provides|offer|offers|receive|receives|get|gets|come|comes|ship|ships|arrive|"
    r"arrives|take|takes|need|needs|require|requires|apply|applies|allow|allows|accept|accepts|cost|costs|charge|"
    r"charges|cover|covers|qualify|qualifies|must|can|may|will|should|is|are|was|were|has|have|do|does)\b",
    re.I,
)


def split_claims(answer: str) -> list[str]:
    """Split an answer into sentence-level claims, then into clauses joined by coordinating words.

    A clause is only split off when both sides look like they contain a verb/predicate, so
    "returns and exchanges" stays together while "you can return it and we refund you" splits.
    """
    claims: list[str] = []
    for sentence in split_sentences(answer):
        parts = CLAIM_BREAK.split(sentence)  # even indexes: clauses, odd indexes: the joining words
        merged: list[str] = []
        for i in range(0, len(parts), 2):
            joiner = parts[i - 1] if i > 0 else ""
            joiner = (" " + joiner.strip() + " ") if joiner.strip() not in (";", ",", "") or not joiner else joiner.strip() + " "
            piece = (parts[i] or "").strip(" ,.)(")
            if not piece:
                continue
            starts_clause = bool(VERBISH.search(piece)) and len(piece.split()) >= 3
            left_is_clause = len(merged[-1].split()) >= 3 if merged else False
            if merged and not (starts_clause and left_is_clause and VERBISH.search(merged[-1])
                    and not STARTS_WITH_VERB.match(piece)):
                merged[-1] = f"{merged[-1]}{joiner}{piece}"
            else:
                merged.append(piece)
        claims.extend(m.rstrip(".!?") for m in merged if len(m.split()) >= 2 or re.search(r"\d", m))
    return claims


def stem(word: str) -> str:
    if word in SYNONYMS:
        return SYNONYMS[word]
    for suffix in ("ingly", "edly", "ing", "ies", "ied", "es", "ed", "s", "ly"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            base = word[: -len(suffix)] + ("y" if suffix in ("ies", "ied") else "")
            if len(base) > 3 and base[-1] == base[-2] and base[-1] not in "sl":
                base = base[:-1]  # wrapping -> wrapp -> wrap
            return SYNONYMS.get(base, base)
    return word


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z][a-z'-]*", (text or "").lower())
            if w not in STOPWORDS and w not in NUMBER_WORDS and len(w) > 1]


def content_terms(text: str) -> set[str]:
    words = _words(text)
    return {stem(w) for w in words if w not in STOPWORDS and w not in NUMBER_WORDS and len(w) > 1}


def _to_number(raw: str) -> float | None:
    raw = raw.lower()
    if raw in NUMBER_WORDS:
        return float(NUMBER_WORDS[raw])
    try:
        return float(raw)
    except ValueError:
        return None


def extract_numbers(text: str) -> list[tuple[str, float]]:
    """Return (unit, value) pairs. Units: money, day, hour, percent, bare (weeks/months/years are converted to days)."""
    found: list[tuple[str, float]] = []
    # "5 to 7 business days" -> "5 business days to 7 business days" so both ends carry the unit.
    text = RANGE_RE.sub(lambda m: f"{m.group(1)} {m.group(3)} {m.group(2)} {m.group(3)}", text or "")
    for m in NUM_RE.finditer(text):
        if m.group("amt1") or m.group("amt2"):
            found.append(("money", float(m.group("amt1") or m.group("amt2"))))
        elif m.group("num"):
            value = _to_number(m.group("num"))
            if value is None:
                continue
            unit = m.group("unit").lower().replace("business ", "").rstrip("s")
            if unit in DAYS_PER:  # normalise weeks/months/years to days so "2 weeks" and "14 days" compare
                unit, value = "day", value * DAYS_PER[unit]
            found.append(("percent" if unit in ("%", "percent") else unit, value))
        elif m.group("bare"):
            found.append(("bare", float(m.group("bare"))))
    if NO_CHARGE.search(text or "") and ("money", 0.0) not in found:
        found.append(("money", 0.0))
    return found


def is_negated(text: str) -> bool:
    # "no fee"/"free" are about a zero charge, not a negated statement, so ignore that pattern.
    cleaned = NO_CHARGE.sub(" ", text or "")
    return bool(NEGATION.search(cleaned))
