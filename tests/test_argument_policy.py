"""A positional permission is a conditional structural question."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import tempfile
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Request, review_cli
from jstring.git_snapshot import GitPair
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from tests.test_argument_dependency import PLAIN, PATH, request as dependency


FACT, QUEUE = "argument_policy", "argument-policy"
ALLOW = [2, 1, 2]


def request(code=PLAIN, **opts):
    q = dependency(code)
    return Request(q.file, q.start, q.end, FACT, dict({"entry":"sketch", "allow":ALLOW}, **opts))


def ask(code=PLAIN, **opts):
    return Inspector({PATH:code}).decide(request(code, **opts)).to_dict()


def report(code=PLAIN, **opts):
    q = request(code, **opts)
    point = dict(file=PATH, ruleId="drawing", text=code.encode()[q.start:q.end].decode(),
                 range=dict(byteOffset=dict(start=q.start, end=q.end)))
    return review(None, {PATH:code.encode()}, [point], whole_match=True, facts=FACT, contract=q.contract)


class PolicyTests(TestCase):
    def test_each_output_and_both_authorities(self):
        f = ask()["answer"]["facts"][FACT]
        self.assertEqual(f["comparison"], "absent")
        self.assertEqual(f["dependencies"], [2, 1, 2])
        self.assertEqual(f["allow"], f["baseline"])
        self.assertIsNot(f["allow"], f["baseline"])
        for rejected, sender, conflict in (([0, 1, 2], [2, 1, 2], [2, 0, 0]),
                                            ([2, 1, 2], [2, 0, 2], [0, 0, 0]),
                                            ([2, 1, 0], [2, 1, 0], [0, 0, 0])):
            f = ask(allow=rejected, baseline=sender)["answer"]["facts"][FACT]
            self.assertEqual(f["comparison"], "present")
            self.assertEqual(f["disputed"], conflict)
            self.assertEqual(f["blocked"], [d & ~v for d, v in zip(ALLOW, rejected)])
            self.assertEqual(f["baselineBlocked"], [d & ~v for d, v in zip(ALLOW, sender)])
        self.assertEqual(ask(allow=[1, 2, 1])["answer"]["facts"][FACT]["blocked"], [2, 1, 2])

    def test_contract_validation_and_unknown(self):
        for opts in (dict(allow=[]), dict(allow=[True]), dict(allow=[1.0]), dict(allow=[-1]),
                     dict(allow=[256]), dict(allow=[1]*9), dict(inputMask=1), dict(outputMask=1),
                     dict(baseline=[]), dict(baseline=[2]), dict(allow=(1,)), dict(allow=[[1]])):
            self.assertEqual(ask(**opts)["reason"], "invalid_input")
        for opts in (dict(allow=[2]), dict(allow=[2, 1, 2, 1]), dict(allow=[0, 1, 4]),
                     dict(baseline=[7, 7, 7]), dict(entry="other")):
            self.assertEqual(ask(**opts)["reason"], "unsupported")
            self.assertTrue(select(report(**opts), QUEUE)[0])
        self.assertEqual(ask(PLAIN.replace("x, t +", "missing(x), t +"))["reason"], "unsupported")

    def test_sql_columns(self):
        sql = "WITH s(x,y) AS (SELECT red, blue FROM ink) SELECT y, x+y FROM s"
        ev = Inspector({"p.sql":sql+";"})
        opts = dict(entry="s", selection="columns", allow=[2, 1], baseline=[2, 3])
        req = Request("p.sql", 0, len(sql), FACT, opts)
        f = ev.decide(req).to_dict()["answer"]["facts"][FACT]
        self.assertEqual((f["dependencies"], f["disputed"]), ([2, 3], [0, 2]))

    def test_decisions_isolated_across_batch(self):
        ev = Inspector({PATH:PLAIN})
        reqs = [request(), request(baseline=[0, 0, 0]), dependency(PLAIN, outputMask=7),
                request(allow=[1, 1, 1]), request(allow=[7, 0, 0]), request()]
        batch = ev.decide_many(reqs)
        self.assertEqual([r.to_dict() for r in batch], [ev.decide(r).to_dict() for r in reqs])
        batch[0].answer["facts"][FACT]["allow"].clear()
        batch[0].answer["facts"][FACT]["nodes"][0].clear()
        self.assertEqual(ALLOW, [2, 1, 2])
        self.assertEqual(batch[-1].to_dict(), ev.decide(request()).to_dict())

    def test_queue_rechecks_graph_permissions_and_dispute(self):
        ok = report()
        self.assertFalse(select(ok, QUEUE)[0])
        for key, value in (("allow", [2, 0, 2]), ("baseline", [2, 1, 0]), ("allow", [3, True, 2]),
                           ("blocked", [0, 1, 0]), ("baselineBlocked", [1, 0, 0]),
                           ("disputed", []), ("inputMask", 2), ("dependencies", [0, 0, 0]),
                           ("roots", [0]), ("nodes", [])):
            page = deepcopy(ok)
            page["items"][0]["after"]["facts"][FACT][key] = value
            self.assertTrue(select(page, QUEUE)[0], key)
        page = report(baseline=[0, 1, 2])
        self.assertTrue(select(page, QUEUE)[0])
        self.assertEqual(json.loads(context_json(page, queue=QUEUE))["queue"]["selected"], 1)
        page = report(allow=[0, 1, 2])
        self.assertTrue(select(page, QUEUE)[0])

    def test_paired_cli_preserves_before_violation(self):
        from tests.test_review_contract import record
        cli = argparse.ArgumentParser()
        review_cli.add_review(cli.add_subparsers())
        pair = (PLAIN.replace("draw(t, x", "draw(x, t"), PLAIN)
        snapshots = GitPair("1"*40, "2"*40, *({PATH:s.encode()} for s in pair))
        with tempfile.TemporaryDirectory() as folder:
            paths = [Path(folder)/key for key in ("before", "after")]
            for path, source in zip(paths, pair):
                raw = source.split("    ")[-1].strip()
                path.write_text(json.dumps(record(PATH, source, raw)), encoding="utf-8")
            args = cli.parse_args(["review", "--base", "1"*40, "--before", str(paths[0]),
                                   "--after", str(paths[1]), "--match", "--pair-by-context", "--format",
                                   "context", "--facts", FACT, "--contract", json.dumps(request().contract),
                                   "--queue", QUEUE, "--", PATH])
            with patch("jstring.git_snapshot.read_pair", return_value=snapshots), patch(
                    "jstring.review_cli._write_output") as out:
                args.run(args)
            page = json.loads(out.call_args.args[0])
            self.assertGreater(page["queue"]["selected"], 0)

    def test_snapshot_before_lazy_input(self):
        q = request()
        allow, baseline = ALLOW.copy(), ALLOW.copy()

        def points():
            allow[0] = baseline[0] = 0
            yield dict(file=PATH, ruleId="drawing", text=PLAIN.encode()[q.start:q.end].decode(),
                       range=dict(byteOffset=dict(start=q.start, end=q.end)))

        page = review(None, {PATH:PLAIN.encode()}, points(), whole_match=True, facts=FACT,
                      contract=dict(entry="sketch", allow=allow, baseline=baseline))
        self.assertFalse(select(page, QUEUE)[0])
