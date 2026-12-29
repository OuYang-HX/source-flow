"""Protocol-only checks. No analyzer, TypeScript runtime, compiler or parser."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import declared_truth as dt


def answer(query, verdict="unknown", assumptions=()):
    start, end = query["span"]
    point = dict(start=start, end=end)
    unknown = verdict == "unknown"
    fact = dict(byteOffset=point.copy(), verdict=verdict, complete=not unknown,
                assumptions=list(assumptions), reasons=["unmodeled"] if unknown else [])
    return dict(file=query["file"], language=query["language"], line=query["line"],
                byteOffset=point, facts=dict(declared_truth=fact))


class DeclaredTruthInventory(unittest.TestCase):
    def test_independent_falsy_and_nullish_classes(self):
        # Columns are ToBoolean, == null, === null, === undefined,
        # ?? true, ?? false, === false, === 0, === ''.
        columns = ("x", "x == null", "x === null", "x === undefined", "x ?? true", "x ?? false",
                   "x === false", "x === 0", "x === ''")
        expected = {
            "null": "011010000", "undefined": "010110000", "false": "000000100",
            "+0": "000000010", "-0": "000000010", "empty": "000000001", "NaN": "000000000",
            "true": "100011000", "one": "100011000", "label": "100011000",
            "other-number": "100011000", "other-text": "100011000",
        }
        self.assertEqual({v for _, values in dt._DOMAINS for v in values}, set(expected))
        for symbol, bits in expected.items():
            result = dt._choices(symbol)
            self.assertEqual("".join("1" if result[k] else "0" for k in columns), bits)
            self.assertIs(result["!x"], not result["x"])
            self.assertTrue(result["x || true"])
            self.assertFalse(result["x && false"])

    def test_optional_domains_and_strict_exclusion(self):
        domains = dict(dt._DOMAINS)
        self.assertEqual(domains["x?: 1"], ("one", "undefined"))
        self.assertEqual(set(domains["x?: 0 | null"]), {"+0", "-0", "null", "undefined"})
        self.assertNotIn("null", domains["x: string"])
        self.assertNotIn("undefined", domains["x: number"])
        self.assertIn("NaN", domains["x: number"])
        self.assertEqual(set(domains["x: 0 | false | ''"]), {"+0", "-0", "false", "empty"})

    def test_prior_assignment_and_narrowing(self):
        rows = list(dt._branches()) + list(dt._writes())
        expected = Counter((label["group"], label["basis"]) for _, label in rows)
        self.assertEqual(expected["early-return", "empty"], 4)
        self.assertEqual(expected["early-return", "declared"], 7)
        self.assertEqual(expected["join", "mixed"], 2)
        self.assertEqual(expected["join", "independent"], 2)
        self.assertEqual(expected["overwrite", "independent"], 6)
        for query, label in rows:
            if label["group"] == "reassignment":
                self.assertEqual(label["verdict"], "always-false" if "x = false" in query["source"] else "always-true")
            if label["group"] == "overwrite" and "x = 0;" in query["source"]:
                self.assertEqual(label["witnesses"], [("+0", False)])
            if label["basis"] == "empty":
                self.assertEqual(label["witnesses"], [])
                self.assertEqual(label["verdict"], "unknown")

    def test_frozen_denominators_and_exact_offsets(self):
        inputs, labels = dt.freeze()
        stats = dt.summary(inputs, labels)
        self.assertEqual((dt.digest(inputs), dt.digest(labels)), (dt.INPUTS, dt.LABELS))
        self.assertEqual((stats["total"], stats["distinct"]), (241, 241))
        self.assertEqual(stats["basis"], {"declared": 109, "independent": 38, "mixed": 65,
                                         "empty": 4, "unsupported": 25})
        for query, label in zip(inputs, labels, strict=True):
            self.assertEqual(query["id"], label["id"])
            self.assertEqual(set(query), {"file", "language", "line", "span", "source", "id"})
            raw = query["source"].encode()
            start, end = query["span"]
            self.assertTrue(raw[start:end].decode().strip())
            self.assertEqual(raw[:start].count(b"\n") + 1, query["line"])
            self.assertNotIn("§", query["source"])
            self.assertLess(len(raw[:start].decode()), start)
            if label["basis"] == "mixed":
                self.assertEqual({v for _, v in label["witnesses"]}, {False, True})
            if label["required"]:
                self.assertEqual(label["required"], ["declared TypeScript types"])
                self.assertEqual(label["basis"], "declared")


class DeclaredTruthProjection(unittest.TestCase):
    def setUp(self):
        self.inputs, self.labels = dt.freeze()

    def sample(self, basis):
        return next((q, l) for q, l in zip(self.inputs, self.labels, strict=True) if l["basis"] == basis)

    def test_direction_and_assumptions(self):
        for basis in ("independent", "declared"):
            q, label = self.sample(basis)
            verdict = label["verdict"]
            self.assertEqual(dt.project(q, label, answer(q, verdict, label["required"])), basis)
            extra = [*label["required"], "non-null inputs"]
            self.assertEqual(dt.project(q, label, answer(q, verdict, extra)), "extra-assumptions")
            opposite = "always-false" if verdict == "always-true" else "always-true"
            self.assertEqual(dt.project(q, label, answer(q, opposite, label["required"])), "wrong-direction")
            self.assertEqual(dt.project(q, label, answer(q)), "unresolved")
        q, label = self.sample("declared")
        for assumptions in ([], ["strictNullChecks"], ["declared TypeScript types and non-null"]):
            self.assertEqual(dt.project(q, label, answer(q, label["verdict"], assumptions)), "missing-assumption")

    def test_mixed_empty_and_unsupported_are_different(self):
        for basis, grade in (("mixed", "false-constant"), ("empty", "empty-direction"),
                             ("unsupported", "unsupported-direction")):
            q, label = self.sample(basis)
            self.assertEqual(dt.project(q, label, answer(q)), "protected")
            self.assertEqual(dt.project(q, label, answer(q, "always-true", [dt.ASSUMPTION])), grade)

    def test_no_fallback_to_other_facts_and_exact_locations(self):
        q, label = self.sample("declared")
        result = answer(q)
        result["facts"]["truth"] = result["facts"].pop("declared_truth")
        self.assertEqual(dt.project(q, label, result), "invalid")
        for key, bad in (("line", False), ("language", "javascript"), ("file", "Another.ts")):
            self.assertEqual(dt.project(q, label, {**answer(q), key: bad}), "misplaced")
        for inner in (True, False):
            result = answer(q)
            where = result["facts"]["declared_truth"] if inner else result
            where["byteOffset"]["end"] -= 1
            self.assertEqual(dt.project(q, label, result), "misplaced")
        self.assertEqual(dt.project(q, label, {"exception": "MockError"}), "exception")

    def test_malformed_replies(self):
        q, label = self.sample("mixed")
        for field, wrong in (("assumptions", [" "]), ("reasons", []), ("complete", 0),
                             ("complete", True), ("verdict", "always-false"), ("reasons", "unknown")):
            result = answer(q)
            result["facts"]["declared_truth"][field] = wrong
            self.assertEqual(dt.project(q, label, result), "invalid")
        result = answer(q, "always-false")
        result["facts"]["declared_truth"]["reasons"] = ["partial evidence"]
        self.assertEqual(dt.project(q, label, result), "invalid")

    def test_simulated_complete_list_and_input_separation(self):
        seen = []

        class Fake:
            def __init__(self, files):
                self.files = files

            def at(self, file, start, end, *, facts):
                seen.append((self.files, file, start, end, facts))
                if len(seen) == 3:
                    raise RuntimeError("private data")
                return answer(queries[len(seen) - 1])

        queries = self.inputs
        predictions = dt._query(queries, Fake)
        self.assertEqual(seen, [({q["file"]: q["source"]}, q["file"], *q["span"], "declared_truth")
                                for q in queries])
        self.assertEqual(predictions["rows"][2]["answer"], {"exception": "RuntimeError"})
        grades = dt.score(queries, self.labels, predictions)
        self.assertEqual(sum(grades["totals"].values()), 241)
        self.assertEqual(grades["rows"][2]["outcome"], "exception")

    def test_reordering_loss_and_mutation_rejected(self):
        predictions = dict(inputs=dt.INPUTS, rows=[dict(id=q["id"], answer=answer(q)) for q in self.inputs])
        for rows in (predictions["rows"][:-1], list(reversed(predictions["rows"])), predictions["rows"] * 2):
            with self.assertRaises(ValueError):
                dt.score(self.inputs, self.labels, dict(predictions, rows=rows))
        changed = deepcopy(self.labels)
        changed[0]["basis"] = "changed"
        with self.assertRaises(ValueError):
            dt.score(self.inputs, changed, predictions)
        with self.assertRaises(ValueError):
            dt.score(self.inputs[1:], self.labels, predictions)


if __name__ == "__main__":
    unittest.main()
