# Grounded or not

A small, deterministic checker that decides whether an AI customer-support answer is **grounded** in a reference policy. It splits the answer into atomic claims and gives each claim a verdict (`supported`, `unsupported`, `contradicts`, `off_topic`), the policy sentence used as evidence, and a short explanation. It then rolls the claims up into one overall verdict, which can also be `partial`.

Pure Python standard library. No API keys, no pip installs, no network.

## Run it

```bash
# One example case (JSON with "policy", "answer" and optional "required_facts")
python3 -m grounded_checker --case examples/partial.json

# Same result as JSON
python3 -m grounded_checker --case examples/contradicts.json --json

# Your own files, or inline strings
python3 -m grounded_checker --policy policy.txt --answer answer.txt --required-facts facts.json
python3 -m grounded_checker --policy-text "Returns are accepted within 30 days." --answer-text "You can return within 60 days."
```

Run all five example cases:

```bash
for f in examples/*.json; do echo "== $f"; python3 -m grounded_checker --case "$f"; done
```

## Test it

```bash
python3 -m unittest discover -s tests -v
```

## Example output (`examples/contradicts.json`)

```text
Overall verdict: CONTRADICTS  supported=0, unsupported=0, contradicts=3, off_topic=0

1. [XX] CONTRADICTS: You can return unused items within 60 days of delivery for a full refund
     evidence: Customers may return unused items within 30 days of delivery for a full refund.
     why: The claim is about the same rule as the policy but disagrees: 60 day(s) vs policy 30 day(s).
2. [XX] CONTRADICTS: There is no return shipping fee for any item
     evidence: Return shipping is free for defective items; otherwise a $6 return shipping fee is deducted from the refund.
     why: The claim is about the same rule as the policy but disagrees: negation differs from the policy.
3. [XX] CONTRADICTS: Final sale items can always be returned
     evidence: Items marked as final sale cannot be returned.
     why: The claim is about the same rule as the policy but disagrees: negation differs from the policy.
```

## Layout

```text
grounded_checker/
  __init__.py     exposes check(policy, answer, required_facts=None)
  __main__.py     enables `python3 -m grounded_checker`
  cli.py          argparse CLI, text or JSON output
  text.py         sentence/claim splitting, stemming, synonyms, numbers, negation
  checker.py      per-claim verdicts, overall verdict, missing required facts
examples/         five hand-written policy vs. answer cases (supported, unsupported, partial, contradicts, off_topic)
tests/            unittest suite
```

## How the checker works

1. **Split the policy into sentences.** These are the units of evidence. Bullet markers are stripped.
2. **Split the answer into atomic claims.** First by sentence, then on 