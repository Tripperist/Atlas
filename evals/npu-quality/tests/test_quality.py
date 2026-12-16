"""Offline tests for quality.py: no geniex, no model. Run from the repository root:

    python -m unittest discover -s evals/npu-quality/tests -v
"""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import quality as q  # noqa: E402

# What `geniex infer` printed for one short answer on GenieX v0.13.0: spinner frames, cursor and bracketed-paste
# escapes, the answer, a blank line, then the stats line.
SAMPLE = ("\x1b[?25l\x1b[?2004h\r\U0001F30Eloading model...\r\U0001F30Fencoding...\r\x1b[2K\r\x1b[?2004l\x1b[?25h"
          "\x1b[?1002l\x1b[?1003l\x1b[?1006l391\n\n— 36.8 tok/s • 3 tok —\n")

# pid -> (an answer that must pass, an answer that must fail)
CASES = {
    "math1": ("391", "392"), "math2": ("9999", "21099"), "math3": ("160", "To find out, first compute 60 / 45"),
    "math4": ("19", "7"), "logic1": ("Yes.\n\nBecause...", "No."), "cmp1": ("9.9", "9.11"),
    "fact1": ("Canberra", "Sydney"), "fact2": ("Au", "Ag"), "fact3": ("1945", "1944"), "fact4": ("Jupiter", "Saturn"),
    "fact5": ("Austen", "Dickens"), "fmt1": ("OK", "OK, here you go"), "fmt2": ("red, blue, yellow", "red, blue"),
    "json1": ('```json\n{"name": "Ada", "age": 36}\n```', '{"name": "Ada", "age": "36"}'),
    "json2": ("[2, 3, 5, 7, 11]", "[1, 2, 3, 5, 7]"), "code1": ("1024", "100"), "code2": ("ababab", "abbccdd"),
    "tool1": ('{"name": "get_weather", "arguments": {"city": "Lisbon", "unit": "c"}}',
              '{"name": "get_weather", "arguments": {"city": "Lisbon", "unit": "f"}}'),
    "tool2": ('{"name": "search_trips", "arguments": {"origin": "Seattle", "destination": "Tokyo", "date": "2027-03-14"}}',
              '{"name": "search_trips", "arguments": {"origin": "Seattle", "destination": "Tokyo", "date": "2027-03-15"}}'),
    "tool3": ('{"name": "convert_currency", "arguments": {"amount": 250, "from": "EUR", "to": "USD"}}',
              '{"name": "convert_currency", "arguments": {"amount": 25, "from": "EUR", "to": "USD"}}'),
    "tool4": ('{"name": "get_weather", "arguments": {"city": "Oslo", "unit": "f"}}',
              '{"name": "get_weather", "arguments": {"city": "Oslo", "unit": "c"}}'),
    "tool5": ("A leap year has 366 days.", '{"name": "get_weather", "arguments": {"city": "x", "unit": "c"}}'),
}


class Parse(unittest.TestCase):
    def test_answer_and_stats_are_separated_from_the_spinner(self):
        self.assertEqual(q.parse_output(SAMPLE), ("391", 36.8, 3))

    def test_a_missing_stats_line_is_reported_not_guessed(self):
        text, tok_s, tokens = q.parse_output("\x1b[?25l\rencoding...\r391\n")
        self.assertEqual(text, "391")
        self.assertIsNone(tok_s)
        self.assertIsNone(tokens)


class Scoring(unittest.TestCase):
    def test_every_short_prompt_has_a_case(self):
        self.assertEqual({p[0] for p in q.PROMPTS}, set(CASES))

    def test_a_right_answer_passes_and_a_wrong_one_fails(self):
        for pid, (good, bad) in CASES.items():
            with self.subTest(pid=pid):
                self.assertTrue(q.check(pid, good), f"{pid} should pass {good!r}")
                self.assertFalse(q.check(pid, bad), f"{pid} should fail {bad!r}")

    def test_categories_are_the_documented_ones(self):
        self.assertEqual({p[1] for p in q.PROMPTS}, set(q.CATEGORIES))
        self.assertEqual(len(q.PROMPTS), 22)

    def test_an_unknown_prompt_id_is_an_error(self):
        with self.assertRaises(KeyError):
            q.check("nope", "x")


class LongContext(unittest.TestCase):
    def test_the_document_is_the_same_every_time_and_the_size_the_docs_say(self):
        doc = q.build_document()
        self.assertEqual(doc, q.build_document())
        self.assertTrue(9000 < len(doc) < 10500, len(doc))
        self.assertTrue(1500 < len(doc.split()) < 1800, len(doc.split()))

    def test_each_fact_is_in_the_document_once_in_depth_order(self):
        doc = q.build_document()
        at = []
        for fact, _, _ in q.FACTS:
            self.assertEqual(doc.count(fact), 1, fact)
            at.append(doc.index(fact))
        self.assertEqual(at, sorted(at))
        self.assertLess(at[0] / len(doc), 0.1)
        self.assertGreater(at[-1] / len(doc), 0.9)

    def test_an_answer_pattern_matches_its_fact_and_nothing_in_the_filler(self):
        doc = q.build_document()
        filler = doc
        for fact, _, _ in q.FACTS:
            filler = filler.replace(fact, "")
        for fact, _, rx in q.FACTS:
            self.assertTrue(re.search(rx, fact.lower()), rx)
            self.assertFalse(re.search(rx, filler.lower()), f"{rx} appears in the filler")

    def test_the_questions_are_scored_by_their_pattern(self):
        prompts = q.longctx_prompts()
        self.assertEqual(len(prompts), 8)
        pid, _, _, _, rx = prompts[5]
        self.assertTrue(q.check(pid, "It takes 9 business days.", rx))
        self.assertFalse(q.check(pid, "It takes 19 business days.", rx))


class Plan(unittest.TestCase):
    def test_the_default_plan_is_both_parts_for_two_variants(self):
        self.assertEqual(len(q.plan_runs(["qwen3-4b"], ["cpu", "npu"])), (22 + 8) * 2)

    def test_the_parts_can_be_left_out(self):
        self.assertEqual(len(q.plan_runs(["qwen3-4b"], ["cpu", "npu"], longctx=False)), 22 * 2)
        self.assertEqual(len(q.plan_runs(["qwen3-4b"], ["cpu", "npu"], short=False)), 8 * 2)

    def test_the_determinism_option_repeats_one_variant(self):
        runs = q.plan_runs(["qwen3-4b"], ["cpu", "npu"], determinism=True)
        self.assertEqual(len(runs), (22 + 8) * 3)
        self.assertEqual({r[1] for r in runs if r[2] == 1}, {"npu"})


def row(model, variant, pid, text, rep=0, rc=0, tok_s=30.0, category=None, expect=None):
    r = {"model": model, "variant": variant, "rep": rep, "id": pid, "text": text, "rc": rc, "tok_s": tok_s,
         "tokens": 3, "seconds": 1.0, "category": category or ("longctx" if pid.startswith("ctx") else "reasoning")}
    if expect:
        r["expect"] = expect
    return r


class Summary(unittest.TestCase):
    def setUp(self):
        self.rows = [
            row("m", "cpu", "math1", "391"), row("m", "npu", "math1", "391"),
            row("m", "cpu", "math2", "9999"), row("m", "npu", "math2", "2109"),        # npu worse
            row("m", "cpu", "math4", "7"), row("m", "npu", "math4", "19"),            # npu better
            row("m", "cpu", "ctx1", "It is 142 euros.", expect=r"\b142\b"), row("m", "npu", "ctx1", "It is 142 euros.", expect=r"\b142\b"),
            row("m", "npu", "math1", "391", rep=1),
        ]

    def test_pass_counts_agreement_and_flips(self):
        s = q.summarize(self.rows)
        npu = s["models"]["m"]["npu"]["parts"]
        self.assertEqual((npu["short"]["passed"], npu["short"]["total"]), (2, 3))
        self.assertEqual((npu["longctx"]["passed"], npu["longctx"]["total"]), (1, 1))
        self.assertEqual(npu["short"]["identicalToReference"], 1)
        self.assertEqual(npu["short"]["worseThanReference"], ["math2"])
        self.assertEqual(npu["short"]["betterThanReference"], ["math4"])
        cpu = s["models"]["m"]["cpu"]["parts"]["short"]
        self.assertEqual((cpu["passed"], cpu["total"]), (2, 3))
        self.assertNotIn("identicalToReference", cpu)

    def test_the_prompt_set_and_the_model_names_are_stated(self):
        s = q.summarize([row("qwen3-4b", "cpu", "math1", "391")])
        self.assertEqual(s["promptSet"], q.PROMPT_SET)
        self.assertEqual(s["modelNames"], {"qwen3-4b": q.MODELS["qwen3-4b"]})

    def test_the_repeat_is_reported(self):
        s = q.summarize(self.rows)
        self.assertEqual(s["models"]["m"]["npu"]["repeatIdentical"], [1, 1])

    def test_unparsed_and_failed_runs_are_counted(self):
        s = q.summarize(self.rows + [row("m", "cpu", "math3", "", rc=1, tok_s=None)])
        self.assertEqual((s["nonzeroExit"], s["unparsed"], s["empty"]), (1, 1, 1))


if __name__ == "__main__":
    unittest.main()
