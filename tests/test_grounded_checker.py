import json
import subprocess
import sys
import unittest
from pathlib import Path

from grounded_checker import check
from grounded_checker.text import extract_numbers, split_claims

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"

POLICY = (
    "Customers may return unused items within 30 days of delivery for a full refund. "
    "Items marked as final sale cannot be returned. "
    "A $6 return shipping fee applies. "
    "Refunds are issued within 5 to 7 business days after we receive the item."
)


def load(name):
    return json.loads((EXAMPLES / f"{name}.json").read_text())


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "grounded_checker", *args],
        cwd=ROOT, capture_output=True, text=True,
    )


class ExampleCaseTests(unittest.TestCase):
    def test_all_five_example_cases(self):
        for name in ("supported", "unsupported", "partial", "contradicts", "off_topic"):
            with self.subTest(case=name):
                case = load(name)
                result = check(case["policy"], case["answer"], case.get("required_facts"))
                self.assertEqual(result["overall"], case["expected_overall"])

    def test_supported_case_marks_every_claim_supported(self):
        case = load("supported")
        result = check(case["policy"], case["answer"])
        self.assertTrue(result["claims"])
        self.assertTrue(all(c["verdict"] == "supported" for c in result["claims"]))

    def test_supported_claims_carry_evidence(self):
        case = load("supported")
        for claim in check(case["policy"], case["answer"])["claims"]:
            self.assertIn(claim["evidence"], case["policy"])
            self.assertTrue(claim["explanation"])

    def test_contradicts_case_finds_number_and_negation_reversals(self):
        case = load("contradicts")
        claims = check(case["policy"], case["answer"])["claims"]
        self.assertIn("60 day(s) vs policy 30 day(s)", claims[0]["explanation"])
        self.assertTrue(all(c["verdict"] == "contradicts" for c in claims))

    def test_partial_case_mixes_supported_and_unsupported(self):
        case = load("partial")
        counts = check(case["policy"], case["answer"])["counts"]
        self.assertGreater(counts["supported"], 0)
        self.assertGreater(counts["unsupported"], 0)


class ClaimSplittingTests(unittest.TestCase):
    def test_splits_sentences_and_coordinated_clauses(self):
        claims = split_claims("You can return it and we will refund you. Thanks!")
        self.assertEqual(claims, ["You can return it", "we will refund you"])

    def test_does_not_split_noun_lists_or_shared_predicates(self):
        self.assertEqual(split_claims("Returns and exchanges are accepted."), ["Returns and exchanges are accepted"])
        self.assertEqual(
            split_claims("Items must be unused and include the receipt."),
            ["Items must be unused and include the receipt"],
        )

    def test_bullets_and_semicolons(self):
        self.assertEqual(
            split_claims("- Refunds take 5 days; returns are free."),
            ["Refunds take 5 days", "returns are free"],
        )


class EdgeCaseTests(unittest.TestCase):
    def verdict(self, answer, policy=POLICY):
        return check(policy, answer)["claims"][0]["verdict"]

    def test_negation_flip_is_a_contradiction(self):
        self.assertEqual(self.verdict("You cannot return unused items within 30 days of delivery."), "contradicts")

    def test_equivalent_negation_is_supported(self):
        self.assertEqual(self.verdict("Final sale items are not eligible for return."), "supported")

    def test_numeric_mismatch_in_days(self):
        self.assertEqual(self.verdict("You can return unused items within 60 days of delivery."), "contradicts")

    def test_numeric_mismatch_in_money_and_free(self):
        self.assertEqual(self.verdict("A $15 return shipping fee applies."), "contradicts")
        self.assertEqual(self.verdict("Return shipping is free."), "contradicts")

    def test_word_numbers_and_weeks_are_normalised(self):
        self.assertEqual(self.verdict("Returns are accepted within two weeks."), "contradicts")
        self.assertEqual(extract_numbers("within two weeks"), [("day", 14.0)])

    def test_ranges_attach_units_to_both_ends(self):
        self.assertEqual(extract_numbers("5 to 7 business days"), [("day", 5.0), ("day", 7.0)])
        self.assertEqual(self.verdict("Refunds take 5 days."), "supported")
        self.assertEqual(self.verdict("Refunds take 10 days."), "contradicts")

    def test_partial_overlap_is_unsupported_not_supported(self):
        self.assertEqual(
            self.verdict("Returns are accepted within 30 days of purchase for store credit only."), "unsupported"
        )

    def test_fabricated_perk_is_unsupported(self):
        self.assertEqual(self.verdict("We offer free pickup from your home for every return."), "unsupported")

    def test_off_topic_claim(self):
        self.assertEqual(self.verdict("The cafeteria serves vegetarian lunch on weekends."), "off_topic")

    def test_empty_answer(self):
        result = check(POLICY, "", ["Final sale items cannot be returned."])
        self.assertEqual(result["claims"], [])
        self.assertEqual(result["overall"], "unsupported")
        self.assertEqual(result["missing_required_facts"], ["Final sale items cannot be returned."])

    def test_empty_policy(self):
        result = check("", "You can return unused items within 30 days.")
        self.assertEqual(result["claims"][0]["verdict"], "off_topic")
        self.assertIsNone(result["claims"][0]["evidence"])

    def test_both_empty(self):
        self.assertEqual(check("", "")["overall"], "unsupported")


class RequiredFactsTests(unittest.TestCase):
    FACTS = ["Returns are accepted within 30 days of delivery.", "Final sale items cannot be returned."]

    def test_missing_required_facts_are_flagged(self):
        case = load("supported")
        self.assertEqual(check(case["policy"], case["answer"], case["required_facts"])["missing_required_facts"], [])
        partial = load("partial")
        self.assertEqual(
            check(partial["policy"], partial["answer"], partial["required_facts"])["missing_required_facts"],
            ["Final sale items cannot be returned.", "Refunds are issued to the original payment method."],
        )

    def test_all_required_facts_present(self):
        answer = "You can return unused items within 30 days of delivery. Final sale items cannot be returned."
        self.assertEqual(check(POLICY, answer, self.FACTS)["missing_required_facts"], [])

    def test_contradicted_fact_counts_as_missing(self):
        answer = "You can return unused items within 60 days of delivery. Final sale items cannot be returned."
        self.assertEqual(
            check(POLICY, answer, self.FACTS)["missing_required_facts"],
            ["Returns are accepted within 30 days of delivery."],
        )

    def test_no_required_facts_means_no_omissions(self):
        self.assertEqual(check(POLICY, "Anything.")["missing_required_facts"], [])


class CliTests(unittest.TestCase):
    def test_case_file_text_output(self):
        proc = run_cli("--case", "examples/partial.json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Overall verdict: PARTIAL", proc.stdout)
        self.assertIn("Missing required facts:", proc.stdout)

    def test_json_output(self):
        proc = run_cli("--case", "examples/contradicts.json", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["overall"], "contradicts")

    def test_inline_text_arguments(self):
        proc = run_cli("--policy-text", POLICY, "--answer-text", "The company picnic is in July.")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Overall verdict: OFF_TOPIC", proc.stdout)

    def test_missing_arguments_is_an_error(self):
        proc = run_cli()
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--case", proc.stderr)

    def test_missing_file_is_an_error(self):
        proc = run_cli("--case", "examples/does_not_exist.json")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("error:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
