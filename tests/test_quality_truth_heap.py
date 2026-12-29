"""Replay the independent ledger and exercise scoring with mock public answers."""
from collections import Counter
from itertools import product
import unittest

from evaluation.quality import truth_heap as panel


def _mock(item, row):
    a, b = item["span"]
    pos = dict(start=a, end=b)
    known = row["group"] in {"closed", "normal"}
    data = dict(complete=known, verdict=row["verdict"], reasons=[] if known else ["unresolved"],
                byteOffset=pos.copy(), assumptions=["normal evaluation"] if row["group"] == "normal" else [])
    return dict(file=item["file"], line=item["line"], language=item["language"],
                byteOffset=pos, facts={"truth": data})


class TruthHeap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.queries, cls.labels = panel.corpus()
        cls.rows = cls.labels["rows"]
        cls.states = cls.labels["states"]

    def test_frozen_counts(self):
        self.assertEqual(panel.prior._digest(self.queries), panel.INPUTS)
        self.assertEqual(panel.prior._digest(self.labels), panel.LABELS)
        self.assertEqual(len({x["source"] for x in self.queries}), 214)
        self.assertEqual(len(self.states), 29)
        self.assertEqual(Counter(q["language"] for q in self.queries), {"python": 107, "javascript": 107})
        self.assertEqual(Counter(row["group"] for row in self.rows),
                         {"closed": 131, "normal": 25, "mixed": 44, "abrupt": 14})
        self.assertEqual(sum(bool(row["scale"]) for row in self.rows), 54)

    def test_replay_prefix_without_interpreter(self):
        for states in self.states.values():
            self.assertEqual(tuple(tuple(s["bits"]) for s in states), panel.WORLDS)
            for state in states:
                env = {"local": dict(zip(panel.BITS, state["bits"], strict=True))}
                ids = []
                last = None
                for event in state["events"]:
                    kind, owner, *fields = event
                    if kind == "read":
                        key, value = fields
                        self.assertEqual(env[owner][key], value)
                        last = value
                    elif kind == "new":
                        self.assertNotIn(owner, env)
                        ids.append(owner)
                        env[owner] = fields[0].copy()
                    elif kind == "write":
                        key, value = fields
                        if type(value) is not bool:
                            self.assertIn(value, ids)
                        env[owner][key] = value
                    elif kind == "delete":
                        del env[owner][fields[0]]
                    elif kind == "branch":
                        self.assertIs(last, fields[0])
                    else:
                        self.fail("unknown event")
                self.assertEqual(state["final"], dict(locals=env["local"], objects=[env[k] for k in ids]))

    def test_all_probe_reads_match_post_state(self):
        for query, row in zip(self.queries, self.rows, strict=True):
            states = self.states[row["scene"]]
            self.assertEqual("".join(o["result"] for o in row["observations"]), row["table"])
            for state, observation in zip(states, row["observations"], strict=True):
                final = state["final"]
                env = {f"obj{i}": data for i, data in enumerate(final["objects"])}
                env["local"] = final["locals"]
                for kind, owner, key, value in observation["reads"]:
                    self.assertIn(kind, {"has", "read"})
                    actual = key in env[owner] if kind == "has" else env[owner].get(key, "absent")
                    self.assertEqual(actual, value)
                if observation["result"] == "!":
                    self.assertEqual(observation["reads"][-1][-1], "absent")
                    self.assertEqual(observation["error"], "missing-key" if query["language"] == "python"
                                     else "missing-base")
                else:
                    self.assertIsNone(observation["error"])

    def test_hand_checks_against_masks(self):
        for language in ("python", "javascript"):
            observed = {(r["scene"], r["index"]): r["table"]
                        for q, r in zip(self.queries, self.rows, strict=True) if q["language"] == language}

            def check(name, *tables):
                self.assertEqual(tuple(observed[name, i] for i in range(len(tables))), tables)

            yes, no, fail = "T" * 8, "F" * 8, "!" * 8
            check("live-and-saved", no, "FFFFTTTT", "TTTTFFFF", yes)
            check("conditional-detach", "TFTFTFTF", "FFFFFTFT", yes, no)
            check("new-child", no, yes, yes, "FFTTFFTT")
            check("conditional-parent", "TT!!TT!!", "FF!!FF!!", yes, "FF!!FF!!")
            check("chosen-parent", "TT!!TT!!", "!!TT!!TT", fail, fail)
            if language == "python":
                check("remove-only-key", no, fail, no, fail)
            else:
                check("remove-only-key", yes, no, no, no)

    def test_reference_identity_distinct_from_boolean_and_structural_equality(self):
        heap = panel.Heap(panel.WORLDS[0])
        heap.run((panel.Put("a", {}), panel.Put("b", {}), panel.Put("c", "a")))
        self.assertEqual(heap.observe(("alias", "a", "b"), True)["result"], "F")
        self.assertEqual(heap.observe(("alias", "a", "c"), False)["result"], "T")
        with self.assertRaises(ValueError):
            heap.observe(("equal", "a", "b"), True)
        with self.assertRaises(ValueError):
            heap.observe(("alias", "a", "dark"), False)

    def test_model_budget_errors_never_become_abrupt_labels(self):
        heap = panel.Heap(panel.WORLDS[0])
        with self.assertRaisesRegex(ValueError, "transition budget"):
            heap.run((panel.Put("node", True),) * (panel.MAX_COMMANDS + 1))
        with self.assertRaisesRegex(ValueError, "object budget"):
            panel.Heap(panel.WORLDS[0]).run((panel.Put("node", {}),) * (panel.MAX_OBJECTS + 1))
        with self.assertRaisesRegex(ValueError, "oversized"):
            heap.observe("node" + ".slot" * panel.MAX_PATH, True)
        with self.assertRaisesRegex(ValueError, "source budget"):
            scene = panel.Scene("bound", (panel.Put("node", {}),) * 500, ("node",))
            panel.render(scene, "node", True)
        with self.assertRaisesRegex(ValueError, "deletion"):
            panel.Heap(panel.WORLDS[0]).run((panel.Put("node", {}), panel.Drop("node.value")))

    def test_four_groups_with_all_eight_world_patterns(self):
        for table in product("TF!", repeat=8):
            group, verdict = panel.classify("".join(table))
            if table.count("!") == 8:
                expected = "abrupt", "unknown"
            elif "T" in table and "F" in table:
                expected = "mixed", "unknown"
            else:
                expected = ("normal" if "!" in table else "closed", "always-true" if "T" in table else "always-false")
            self.assertEqual((group, verdict), expected)

    def test_mock_pairs_and_overclaim(self):
        rows = [dict(id=q["id"], answer=_mock(q, e)) for q, e in zip(self.queries, self.rows, strict=True)]
        run = dict(inputs=panel.INPUTS, rows=rows)
        result = panel.score(self.queries, self.labels, run)
        self.assertEqual(len(result["pairs"]), 107)
        self.assertTrue(all(set(k) == {"javascript", "python"} for k in result["pairs"].values()))
        self.assertEqual(result["groups"], dict(closed={"unconditional": 131}, normal={"conditional": 25},
                                                mixed={"protected": 44}, abrupt={"protected": 14}))
        for row, label in zip(rows, self.rows, strict=True):
            data = row["answer"]["facts"]["truth"]
            if label["group"] == "normal":
                data["assumptions"] = []
            if label["group"] == "abrupt":
                data.update(verdict="always-false", reasons=[], complete=True, assumptions=["normal evaluation"])
        changed = panel.score(self.queries, self.labels, run)
        self.assertEqual(changed["groups"]["normal"], {"missing-assumption": 25})
        self.assertEqual(changed["groups"]["abrupt"], {"false-constant": 14})
        rows.pop()
        with self.assertRaises(ValueError):
            panel.score(self.queries, self.labels, run)

    def test_mock_public_query_and_bad_order(self):
        calls = []

        class Mock:
            def __init__(self, files):
                self.files = files

            def at(self, file, start, end, *, facts):
                calls.append((file, self.files[file], start, end, facts))
                raise RuntimeError("simulated")

        run = panel.predict(self.queries, Mock)
        self.assertEqual(calls, [(q["file"], q["source"], *q["span"], "truth") for q in self.queries])
        report = panel.score(self.queries, self.labels, run)
        self.assertEqual(Counter(row["status"] for row in report["details"]), {"exception": 214})
        run["rows"].reverse()
        with self.assertRaises(ValueError):
            panel.score(self.queries, self.labels, run)
