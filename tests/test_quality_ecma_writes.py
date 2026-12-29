"""Protocol checks on synthetic responses only. No source analysis."""
from copy import deepcopy
from itertools import product
import unittest

from evaluation.quality import ecma_writes as trial


def _row(label):
    """Build a consistent mock envelope from the independently registered sites."""
    status = label["status"]
    obj = dict(kind="local-write-uses", status=status, complete=status != "unknown", reasons=[])
    if status == "unknown":
        obj["reasons"].append("unsupported expression")
    else:
        obj.update(definition=dict(label["origin"], slot=8, id=2, block=1), firstUses=[], stops=[])
        for i, w in enumerate(label["witnesses"], 3):
            if w["kind"] == "read":
                obj["firstUses"].append(dict(w["site"], id=i, slot=8, block=2))
            elif w["kind"] == "overwrite":
                obj["stops"].append(dict(w["site"], kind=w["kind"], definition=i, block=3))
            else:
                obj["stops"].append(dict(kind=w["kind"], definition=None, block=4))
    return dict(id=label["id"], first=obj, repeat=deepcopy(obj))


class FirstEventProtocol(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs, cls.labels = trial.freeze()

    def test_frozen_inputs_and_coordinates(self):
        summary = trial.summary(self.inputs, self.labels)
        self.assertEqual((summary["inputs"], summary["labels"]), (trial.INPUTS, trial.LABELS))
        self.assertEqual((summary["templates"], summary["sources"], summary["total"]), (84, 168, 336))
        self.assertEqual(summary["expected"], {"must": 124, "may": 108, "never": 84, "unknown": 20})
        self.assertEqual(summary["witnesses"], {"read": 256, "overwrite": 108, "cycle": 28, "exit": 88})
        for q, label in zip(self.inputs, self.labels, strict=True):
            self.assertEqual(set(q), {"id", "file", "source", "span"})
            data = q["source"].encode()
            self.assertNotIn(b"@", data)
            name = data[slice(*q["span"])]
            self.assertTrue(name.isalpha())
            sites = [label["origin"], *(w["site"] for w in label["witnesses"] if w["site"])]
            for site in sites:
                file, line, start, end = trial._position(site)
                self.assertEqual((file, line), (q["file"], data[:start].count(b"\n") + 1))
                self.assertEqual(data[start:end], name)

    def test_cut_is_absorbing(self):
        for first, later in product(("next", "r", "w", "exit", "cycle"), repeat=2):
            merged = trial.then(trial.event(first), trial.event(later))
            self.assertEqual(set(merged), {later if first == "next" else first})
        self.assertEqual(set(trial.choice(False, trial.event("r"), trial.event("w"))), {"w"})
        self.assertEqual(set(trial.choice("flag", trial.event("r"), trial.event("w"))), {"w", "r"})

    def test_loop_closure(self):
        e, loop = trial.event, trial.repeat
        self.assertEqual(set(loop(False, e("w"))), {"next"})
        self.assertEqual(set(loop(False, e("w"), after=True)), {"w"})
        self.assertEqual(set(loop(True, e("break"))), {"next"})
        self.assertEqual(set(loop(True, e("continue"))), {"cycle"})
        body = trial.choice("flag", e("continue"), e("w"))
        self.assertEqual(set(loop("test", body)), {"w", "cycle", "next"})
        self.assertEqual(set(trial.then(loop("test", body), e("r"))), {"w", "cycle", "r"})

    def test_all_synthetic_answers_and_reordered_rows(self):
        rows = [_row(l) for l in self.labels]
        report = trial.score(self.labels, dict(inputs=trial.INPUTS, rows=rows))
        self.assertTrue(all(r["outcome"] in {"matched", "protected"} for r in report["rows"]))
        for bad in (rows[:-1], rows[::-1], rows + [rows[-1]]):
            with self.assertRaises(ValueError):
                trial.score(self.labels, dict(inputs=trial.INPUTS, rows=bad))

    def test_read_and_stop_evidence(self):
        label = next(l for l in self.labels if l["status"] == "may" and any(
            w["kind"] == "overwrite" for w in l["witnesses"]))
        for member, expected in (("definition", "wrong-origin"), ("firstUses", "wrong-events"),
                                 ("stops", "wrong-events")):
            row = deepcopy(_row(label))
            field = row["first"][member]
            (field[0] if isinstance(field, list) else field)["line"] += 1
            self.assertEqual(trial.project(label, row)["outcome"], "unstable")
            row["repeat"] = row["first"]
            self.assertEqual(trial.project(label, row)["outcome"], expected)
        row = _row(label)
        row["first"]["firstUses"][0]["slot"] = 7
        row["repeat"] = row["first"]
        self.assertEqual(trial.project(label, row)["outcome"], "invalid")

    def test_aggregated_terminals_and_status(self):
        label = next(l for l in self.labels if l["status"] == "may" and any(
            w["kind"] == "cycle" for w in l["witnesses"]))
        row = _row(label)
        first = row["first"]
        row["repeat"] = first
        cycle = next(s for s in first["stops"] if s["kind"] == "cycle")
        first["stops"].append(dict(cycle, block=114))
        self.assertEqual(trial.project(label, row)["outcome"], "matched")
        first.update(status="must", stops=[])
        self.assertEqual(trial.project(label, row)["outcome"], "wrong-status")

    def test_unknown_is_neither_direction(self):
        boundary = next(x for x in self.labels if x["status"] == "unknown")
        ordinary = next(x for x in self.labels if x["status"] == "never")
        self.assertEqual(trial.project(boundary, _row(ordinary))["outcome"], "unexpected")
        self.assertEqual(trial.project(ordinary, _row(boundary))["outcome"], "unresolved")
        self.assertEqual(trial.project(ordinary, {})["outcome"], "missing")
        self.assertEqual(trial.project(ordinary, dict(exception="Unavailable"))["outcome"], "exception")


if __name__ == "__main__":
    unittest.main()
