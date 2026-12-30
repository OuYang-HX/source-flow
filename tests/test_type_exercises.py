"""Audit the frozen paper protocol without running an analyzer or an example."""

from __future__ import annotations

from copy import deepcopy
from unittest import TestCase

from evaluation.quality import type_exercises as panel


def _expected(q, y):
    if y["role"] == "invalid":
        return dict(rejected="ValueError", reason="shape")
    if y["expect"] is None:
        fact = dict(
            complete=False,
            status="unknown",
            verdict="unknown",
            assumptions=[],
            reasons=["unsupported"],
            parameters=[],
            probes=[],
            inputs=None,
            counts=None,
            trueBits=None,
            falseBits=None,
            trueWitness=None,
            falseWitness=None,
            acceptance=None,
        )
    else:
        fact = deepcopy(y["expect"])
        fact.update(
            assumptions=[
                "closed axes",
                "Python" if q["file"].endswith(".py") else "ECMAScript compatible ArkTS",
            ]
        )
    fact.update(kind="type-partitions", work=42, **q["site"])
    return dict(file=q["file"], facts={q["fact"]: fact}, **q["site"])


def _packet():
    qs, ys = panel.freeze()
    hits = {k: sites for k, (_, _, sites) in panel.population(qs).items()}
    return {q["id"]: _expected(q, y) for q, y in zip(qs, ys, strict=True)}, hits


class TypeExercisesTests(TestCase):
    def test_manifest(self):
        m = panel.manifest()
        self.assertEqual(
            [m[k] for k in ("files", "anchors", "positive", "negative", "guards")], [50, 50, 20, 20, 35]
        )
        self.assertEqual(m["count"], 75)
        self.assertEqual(set(m["contracts"]), {"1287"})
        self.assertEqual(m["available"], ["arkts", "javascript", "python", "tsx", "typescript"])

    def test_paper(self):
        for q, y in zip(*panel.freeze(), strict=True):
            fact = y["expect"]
            if fact is None:
                continue
            axis = q["contract"]["axes"][0]
            # Independent expected type names per classroom requirement and direction.
            py = q["file"].endswith(".py")
            groups = (
                dict(
                    radius=("int", "bool"),
                    caption=("str", "bytes"),
                    visible=("bool", "NoneType"),
                    tint=("float", "int"),
                )
                if py
                else dict(
                    radius=("number", "null"),
                    caption=("string", "boolean"),
                    visible=("boolean", "undefined"),
                    tint=("number", "string"),
                )
            )
            wanted, other = groups[y["family"]]
            for i, t in enumerate(axis):
                accepted = t == wanted or (y["changed"] is True and t == other)
                self.assertEqual(fact["trueBits"][i], str(int(accepted)))
                if y["changed"] is not None:
                    self.assertEqual(q["contract"]["accepted"][i], str(int(t == wanted)))
            self.assertEqual(len(fact["probes"][0]["reachedBits"]), len(axis))
            for j, probe in enumerate(fact["probes"]):
                # Every chain in this registration is a sequence of conjunctions or disjunctions.
                if j:
                    prev = fact["probes"][j - 1]
                    link = q["source"].encode()[prev["byteOffset"]["end"] : probe["byteOffset"]["start"]]
                    choice = "falseBits" if b"||" in link or b" or " in link else "trueBits"
                    self.assertEqual(probe["reachedBits"], prev[choice])
                for i, t in enumerate(axis):
                    reached = probe["reachedBits"][i] == "1"
                    ok = t in probe["tests"] or (
                        probe["kind"] == "instance" and t == "bool" and "int" in probe["tests"]
                    )
                    yes = ok != probe["negative"]
                    self.assertEqual(probe["trueBits"][i], str(int(reached and yes)))
                    self.assertEqual(probe["falseBits"][i], str(int(reached and not yes)))

    def test_positions(self):
        for q, y in zip(*panel.freeze(), strict=True):
            source = q["source"].encode()
            a, b = q["site"]["byteOffset"].values()
            self.assertTrue(source[a:b].startswith((b"def ", b"function ")))
            self.assertEqual(source[b:], b"\n")
            if y["expect"]:
                fact = y["expect"]
                for p in [fact["expression"], fact["parameters"][0]["declaration"], *fact["probes"]]:
                    lo, hi = p["byteOffset"].values()
                    self.assertTrue(a <= lo < hi <= b)
                    self.assertEqual(1 + source[:lo].count(b"\n"), p["line"])

    def test_symmetric_controls(self):
        cells, r = panel.tally(*_packet())
        self.assertEqual(
            r["grades"],
            dict(
                conditional=40,
                abstained=10,
                rejected=10,
                **{"two-sided": 5, "no-policy": 5, "only-missing": 5},
            ),
        )
        self.assertEqual(len(cells), 5)
        for c in cells:
            self.assertEqual(
                [c[k] for k in ("positive", "negative", "negativeRetained", "positiveMissed", "unknown")],
                [4, 4, 4, 0, 0],
            )

    def test_proof_integrity(self):
        q, y = next(zip(*panel.freeze(), strict=True))
        corrupt = (
            lambda f: f["probes"][0].update(reachedBits="0"),
            lambda f: f["parameters"][0].update(index=False),
            lambda f: f["acceptance"].update(extraCount=True),
            lambda f: f["expression"].update(line=77),
            lambda f: f.update(assumptions=[]),
            lambda f: f.update(work=8193),
        )
        for mutation in corrupt:
            reply = _expected(q, y)
            mutation(reply["facts"][q["fact"]])
            self.assertEqual(panel.grade(q, y, reply)["category"], "wrong-proof")
        reply = _expected(q, y)
        reply.update(file="other.py")
        self.assertEqual(panel.grade(q, y, reply)["category"], "wrong-proof")

    def test_unknown_is_not_negative(self):
        q, y = next(zip(*panel.freeze(), strict=True))
        unknown = _expected(q, dict(y, expect=None))
        row = panel.grade(q, y, unknown)
        self.assertEqual(row["category"], "unknown")
        self.assertIsNone(row["actual"])
        unknown["facts"][q["fact"]].update(acceptance={"matches": True})
        self.assertEqual(panel.grade(q, y, unknown)["category"], "wrong-proof")

    def test_transport_and_no_spurious_cells(self):
        answers, hits = _packet()
        hits[next(iter(hits))] = []
        cells, r = panel.tally(answers, hits)
        self.assertEqual(len(cells), 4)
        self.assertEqual(r["transport"]["totals"]["complete"], 49)
        answers, hits = _packet()
        sample = next(q for q, y in zip(*panel.freeze(), strict=True) if y["role"] == "depth")
        answers[sample["id"]]["facts"][sample["fact"]].update(complete=True)
        cells, r = panel.tally(answers, hits)
        self.assertEqual(r["grades"]["overclaim"], 1)
        self.assertEqual(len(cells), 4)
        answers.pop(sample["id"])
        with self.assertRaises(ValueError):
            panel.tally(answers, hits)

    def test_order_checks_include_types(self):
        self.assertEqual(panel._comparison({"k": {"n": 1}}, {"k": {"n": True}}), ["k"])
        self.assertEqual(panel._comparison({"a": 1, "b": 2}, {"b": 2, "a": 1}), [])
