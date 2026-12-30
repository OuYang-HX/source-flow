"""The historical ledger stays fixed. Future Inspectors can be measured on it."""
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from evaluation.quality import overload_judge as judge
from evaluation.quality import overload_trial as trial


class OverloadTrialTests(unittest.TestCase):
    def test_sealed_questions_and_reversible_sources(self):
        buf = trial.manifest()
        self.assertEqual(sha256(buf).hexdigest(), "24fb0835b06e0b5feef6353a0483ee02b07c92c281472ca7e714c454f9cdfa56")
        rows = list(map(json.loads, buf.splitlines()))
        self.assertEqual(len(rows), 336)
        self.assertEqual(len({row["id"] for row in rows}), 336)
        self.assertEqual(sum(row["group"] == "typed" for row in rows), 264)
        for row in rows:
            point = row["at"]
            code = row["files"][point["file"]].encode()
            span = point["byteOffset"]
            self.assertEqual(code[:span["start"]].count(b"\n") + 1, point["line"])
            self.assertEqual(code[span["end"] - 1:span["end"]], b")")
        meta = trial.verify()
        self.assertEqual(meta["manifestSha256"], trial.MANIFEST)
        self.assertEqual(meta["generatorSha256"], "c8da84a9f836553707d8507d9b2e51bc76436b7168465e949e624f36c13d6b83")
        self.assertEqual(meta["judgeSha256"], "581e2ff870f3e362bf27f75d3fa4571037c682a29da799731282b74942c68103")
        self.assertEqual(meta["paired"]["strict"], {"gain": 216, "same": 120})
        self.assertEqual(meta["returnAbsent"], {"noReturn": 73, "wasUnresolved": 73})

    def test_first_raw_streams_and_scores_are_independently_recoverable(self):
        for arm, passed, returns in (("baseline", 120, 48), ("candidate", 336, 191)):
            replay = trial.history(arm)
            self.assertEqual(set(replay), {"manifestSha256", "answers", "score"})
            self.assertEqual(len(replay["answers"]), 336)
            self.assertEqual(set(replay["score"]["details"]), set(replay["answers"]))
            totals = replay["score"]["totals"]
            self.assertEqual((totals["strict"], totals["returnPosition"]), (passed, returns))
            self.assertEqual(totals["retained"], 72)
            self.assertEqual(totals.get("overstrong", 0), 0)
            self.assertEqual(json.loads(json.dumps(replay)), replay)
        with self.assertRaises(ValueError):
            trial.history("other")

    def test_live_replay_has_no_dependency_on_historical_verdicts_or_builds(self):
        observed = []

        class FutureInspector:
            def __init__(self, files):
                self.files = files

            def at(self, file, start, end, *, facts):
                observed.append((file, start, end, facts))
                return {"facts": {facts: {"complete": False, "reasons": ["future response"], "evidence": []}}}

        with patch("jstring.Inspector", FutureInspector), patch.object(
                trial, "_metadata", side_effect=AssertionError("read historical answers")):
            forward = trial.run()
            backward = trial.run(reverse=True)
        self.assertEqual(forward, backward)
        rows = list(map(json.loads, trial.manifest().splitlines()))
        expected = [(p["file"], p["byteOffset"]["start"], p["byteOffset"]["end"], "inferred_constraints")
                    for p in (row["at"] for row in rows)]
        self.assertEqual(observed, expected + expected[::-1])
        self.assertEqual(forward["score"]["totals"]["abstained"], 264)
        self.assertEqual(forward["score"]["totals"]["strict"], 72)
        self.assertEqual(set(forward["answers"]), {row["id"] for row in rows})

    def test_return_values_alone_do_not_certify_the_overload(self):
        rows = list(map(json.loads, trial.manifest().splitlines()))
        case = next(row for row in rows if row["group"] == "typed" and len(row["truth"]["values"]) == 2)
        actual = trial.history("candidate")["answers"][case["id"]]
        self.assertEqual(judge.score(case, actual)["metrics"]["strict"], 1)
        competitor = next(site for site in case["declarations"] if site != case["truth"]["target"])
        steps = [dict(competitor, role="callee") if site["role"] == "callee" else site
                 for site in actual["evidence"]]
        wrong = judge.score(case, dict(actual, evidence=steps))["metrics"]
        self.assertEqual(wrong.get("strict", 0), 0)
        self.assertEqual(wrong["competitor"], 1)
        self.assertEqual(wrong["overstrong"], 1)
        too_narrow = judge.score(case, dict(actual, values=actual["values"][:1]))["metrics"]
        self.assertEqual(too_narrow["narrowClaim"], 1)
        self.assertEqual(too_narrow["overstrong"], 1)
