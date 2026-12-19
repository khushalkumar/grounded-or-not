"""Deterministic grounding checker: compares each claim in an AI answer with a reference policy."""
from __future__ import annotations

from .text import _words, stem, content_terms, extract_numbers, is_negated, split_claims, split_sentences

SUPPORTED, UNSUPPORTED, CONTRADICTS, OFF_TOPIC = "supported", "unsupported", "contradicts", "off_topic"
PARTIAL = "partial"

# Thresholds on the share of a claim's content terms found in the best policy sentence.
SUPPORT_COVERAGE = 0.6
TOPIC_OVERLAP = 0.15


def _coverage(claim_terms: set[str], sentence_terms: set[str]) -> float:
    return len(claim_terms & sentence_terms) / len(claim_terms) if claim_terms else 0.0


def _best_sentence(claim: str, sentences: list[str]) -> tuple[int, float]:
    """Pick the policy sentence that best matches the claim.

    Returns (index, coverage). The score is coverage plus a small bonus when the claim's numbers
    appear in the sentence, so "within 30 days" prefers the sentence that also says 30 days.
    Ties go to the sentence with the higher Jaccard similarity, which favours the sentence whose
    topic matches the claim ("refunds take 5 days" -> the refund-timing sentence).
    """
    claim_terms = content_terms(claim)
    claim_nums = set(extract_numbers(claim))
    best = (-1, 0.0, -1.0)
    for i, sentence in enumerate(sentences):
        sentence_terms = content_terms(sentence)
        cov = _coverage(claim_terms, sentence_terms)
        shared_nums = len(claim_nums & set(extract_numbers(sentence)))
        union = len(claim_terms | sentence_terms)
        jaccard = len(claim_terms & sentence_terms) / union if union else 0.0
        score = cov + 0.15 * shared_nums + 0.1 * jaccard
        if score > best[2]:
            best = (i, cov, score)
    return best[0], best[1]


def _number_conflicts(claim: str, sentence: str) -> list[str]:
    """A unit mentioned by both sides with different values is a conflict (30 days vs 60 days)."""
    claim_nums, sent_nums = extract_numbers(claim), extract_numbers(sentence)
    conflicts = []
    for unit in {u for u, _ in claim_nums}:
        c_vals = {v for u, v in claim_nums if u == unit}
        s_vals = {v for u, v in sent_nums if u == unit}
        if s_vals and not (c_vals & s_vals):
            label = "$" if unit == "money" else ""
            suffix = "" if unit in ("money", "bare") else f" {unit}(s)"
            conflicts.append(
                f"{'/'.join(label + f'{v:g}' for v in sorted(c_vals))}{suffix} vs policy "
                f"{'/'.join(label + f'{v:g}' for v in sorted(s_vals))}{suffix}"
            )
    return conflicts


def check_claim(claim: str, sentences: list[str]) -> dict:
    policy_terms = set().union(*(content_terms(s) for s in sentences)) if sentences else set()
    claim_terms = content_terms(claim)
    idx, coverage = _best_sentence(claim, sentences)
    evidence = sentences[idx] if idx >= 0 else None
    topic = _coverage(claim_terms, policy_terms)
    shares_number = bool(set(extract_numbers(claim)) & {n for s in sentences for n in extract_numbers(s)})
    result = {"claim": claim, "evidence": evidence, "coverage": round(coverage, 2)}

    if not claim_terms or (topic < TOPIC_OVERLAP and not (shares_number and topic >= TOPIC_OVERLAP / 2)):
        return {**result, "verdict": OFF_TOPIC, "evidence": None,
                "explanation": "The claim shares almost no content words with the policy, so it is not about it."}

    # Numbers are only compared when the claim is clearly about the same rule as the sentence.
    conflicts = _number_conflicts(claim, evidence) if coverage >= 0.5 else []
    if not conflicts and coverage >= 0.4:
        # Polarity is only compared when the claim is clearly about this sentence.
        if is_negated(claim) != is_negated(evidence) and coverage >= 0.5:
            conflicts.append("negation differs from the policy")
    if conflicts:
        return {**result, "verdict": CONTRADICTS,
                "explanation": "The claim is about the same rule as the policy but disagrees: " + "; ".join(conflicts) + "."}

    evidence_units = {u for u, _ in extract_numbers(evidence)}
    novel_numbers = [n for n in extract_numbers(claim) if n[0] not in evidence_units]
    if coverage >= SUPPORT_COVERAGE and not novel_numbers:
        return {**result, "verdict": SUPPORTED,
                "explanation": f"{int(coverage * 100)}% of the claim's key terms appear in this policy sentence."}

    missing = sorted({w for w in _words(claim) if stem(w) in claim_terms - policy_terms})
    reason = f"Only {int(coverage * 100)}% of the claim's key terms are backed by the closest policy sentence"
    if missing:
        reason += f"; not mentioned in the policy: {', '.join(missing)}"
    if novel_numbers:
        reason += "; introduces numbers not in that sentence"
    return {**result, "verdict": UNSUPPORTED, "explanation": reason + "."}


def _overall(verdicts: list[str]) -> str:
    if not verdicts:
        return UNSUPPORTED
    kinds = set(verdicts)
    if kinds == {SUPPORTED}:
        return SUPPORTED
    if kinds == {OFF_TOPIC}:
        return OFF_TOPIC
    if CONTRADICTS in kinds:
        return CONTRADICTS
    if SUPPORTED in kinds:
        return PARTIAL
    if OFF_TOPIC in kinds and kinds <= {OFF_TOPIC, UNSUPPORTED} and verdicts.count(OFF_TOPIC) > len(verdicts) / 2:
        return OFF_TOPIC
    return UNSUPPORTED


def _fact_present(fact: str, claims: list[dict]) -> bool:
    """A required fact counts as covered if some non-contradicting claim restates it."""
    fact_terms = content_terms(fact)
    fact_nums = set(extract_numbers(fact))
    for c in claims:
        if c["verdict"] in (CONTRADICTS, OFF_TOPIC):
            continue
        cov = _coverage(fact_terms, content_terms(c["claim"]))
        nums_ok = fact_nums <= set(extract_numbers(c["claim"]))
        if cov >= 0.6 and nums_ok and is_negated(fact) == is_negated(c["claim"]):
            return True
    return False


def check(policy: str, answer: str, required_facts: list[str] | None = None) -> dict:
    """Check an AI answer against a policy. Returns overall verdict, per-claim results and omissions."""
    sentences = split_sentences(policy)
    claims = [check_claim(c, sentences) for c in split_claims(answer)]
    missing = [f for f in (required_facts or []) if not _fact_present(f, claims)]
    counts = {v: sum(c["verdict"] == v for c in claims) for v in (SUPPORTED, UNSUPPORTED, CONTRADICTS, OFF_TOPIC)}
    return {
        "overall": _overall([c["verdict"] for c in claims]),
        "counts": counts,
        "claims": claims,
        "missing_required_facts": missing,
    }
