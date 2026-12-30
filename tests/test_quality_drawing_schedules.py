"""Check registered schedule composition and proof rejection independently of timing."""

from copy import deepcopy
from itertools import product
import unittest

from evaluation.quality import drawing_schedules as model


def verify_anchors(q, t):
    for i, events in enumerate(t["lanes"]):
        for event in events:
            text = q["files"][event["file"]].encode()
            lo, hi = event["start"], event["end"]
            assert text[:lo].count(b"\n") + 1 == event["line"]
            assert text[lo:hi].rstrip(b";") in {b"shade()", b"stamp()"}
        loc = q["target"] if i == 0 else q["contract"]["peer"]
        assert all(events[t["selection"][i] - 1][k] == v for k, v in loc.items())


def identity(state):
    return tuple(state["progress"]) + (state["order"],)


def mock(q, t):
    verify_anchors(q, t)
    sizes = list(map(len, t["lanes"]))
    all_small = sum(sizes) <= 10
    seen = {}
    arcs = set()
    leaves = {}
    waits = {}
    count = 0
    if all_small:
        words = (list(w) for n in range(1 + sum(sizes)) for w in product((1, 2), repeat=n))
    else:
        ordered = [1] * sizes[0] + [2] * sizes[1]
        words = [[], ordered, ordered[::-1]]
    for word in words:
        try:
            state, enabled = model.state_of(q, t, word)
        except AssertionError:
            continue
        key = identity(state)
        seen[tuple(word)] = key
        if all_small and word:
            arcs.add((seen[tuple(word[:-1])], key))
        if not enabled:
            count += 1
            leaves[key] = dict(**state, schedule=word)
        elif state["blocked"]:
            waits[state["blocked"][0]] = dict(**state, schedule=word)
    if all_small:
        assert len(arcs) == t["transitions"] and len(set(seen.values())) == t["states"]
        assert count == t["maximalSchedules"]
    answer = dict(
        complete=True,
        reasons=[],
        initial=q["contract"]["initial"],
        lanes=[],
        witnesses=list(leaves.values()),
        waiting=list(waits.values()),
    )
    for k in ("status", "order", "states", "transitions"):
        answer[k] = t[k]
    for i in (0, 1):
        answer["lanes"].append(
            [
                dict(
                    file=r["file"],
                    action=r["action"],
                    line=r["line"],
                    block=2 + j,
                    byteOffset=dict(start=r["start"], end=r["end"]),
                )
                for j, r in enumerate(t["lanes"][i])
            ]
        )
    answer["target"] = dict(answer["lanes"][0][t["selection"][0] - 1])
    answer["peer"] = dict(answer["lanes"][1][t["selection"][1] - 1])
    return answer


def mutations(answer):
    for key in ("states", "transitions"):
        b = deepcopy(answer)
        b[key] += 1
        yield b
    b = deepcopy(answer)
    b["target"]["block"] += 1
    yield b
    b = deepcopy(answer)
    b["lanes"][0][0]["byteOffset"]["end"] -= 1
    yield b
    b = deepcopy(answer)
    b["lanes"][1][-1]["action"] += 1
    yield b
    b = deepcopy(answer)
    b["witnesses"][0]["schedule"].append(3)
    yield b
    b = deepcopy(answer)
    b["witnesses"][0]["owners"].append(0)
    yield b
    b = deepcopy(answer)
    b["witnesses"].pop()
    yield b
    b = deepcopy(answer)
    b["witnesses"].append(answer["witnesses"][0])
    yield b
    if answer["waiting"]:
        b = deepcopy(answer)
        b["waiting"].pop()
        yield b
    if len(answer["lanes"][0]) > 1:
        b = deepcopy(answer)
        b["lanes"][0][-1]["block"] = b["lanes"][0][0]["block"]
        yield b


class DrawingSchedulesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = model.register()

    def test_registration(self):
        self.assertEqual(
            model.digest(self.data), "e6056cb78367d0e3ec379aa7034f1321a69f3f5dbd0bdee471a3414dae4b2ccb"
        )
        info = self.data["inventory"]
        self.assertEqual((info["cases"], info["valid"], info["guards"]), (1402, 1262, 140))
        self.assertEqual((info["terminalProofs"], info["waitProofs"]), (2458, 1246))

    def test_manual_outcomes_and_alternate_evidence(self):
        for q in self.data["queries"]:
            if q["lang"] != "java":
                continue
            t = self.data["labels"][q["id"]]
            if not t["valid"]:
                continue
            with self.subTest(location=q["id"]):
                answer = mock(q, t)
                self.assertEqual(model.check(q, t, answer), [])
                for damaged in mutations(answer):
                    self.assertTrue(model.check(q, t, damaged))

    def test_initial_stall_and_temporary_wait(self):
        stalled = model.reference((1, 2), (2,), (1,), (1, 1))
        self.assertEqual((stalled["states"], stalled["transitions"]), (1, 0))
        self.assertEqual(stalled["waits"], [])
        self.assertEqual(stalled["terminals"][0]["blocked"], [1, 2])
        transient = model.reference((1,), (0, -1), (1, 0), (2, 1))
        self.assertEqual(transient["waits"], [2])
        self.assertEqual(transient["status"], "finish")

    def test_guard_schema_is_strict(self):
        q = next(x for x in self.data["queries"] if not self.data["labels"][x["id"]]["valid"])
        t = self.data["labels"][q["id"]]
        refusal = dict(
            complete=False,
            reasons=["unsupported"],
            status="unknown",
            order="unknown",
            lanes=[],
            initial=[],
            target=None,
            peer=None,
            states=None,
            transitions=None,
            witnesses=[],
            waiting=[],
        )
        self.assertEqual(model.check(q, t, refusal), [])
        self.assertEqual(model.check(q, t, dict(refusal, states=0)), ["guard"])
        self.assertEqual(model.check(q, t, dict(publicRejection="ValueError")), ["guard"])

    def test_two_orders_at_same_endpoint(self):
        observed = model.reference((), (0,), (0, 0), (1, 2))
        self.assertEqual((observed["states"], observed["transitions"]), (7, 7))
        self.assertEqual({tuple(x["progress"]) for x in observed["terminals"]}, {(1, 2)})
        self.assertEqual({x["order"] for x in observed["terminals"]}, {"before", "after"})


if __name__ == "__main__":
    unittest.main()
