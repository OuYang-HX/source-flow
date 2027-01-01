"""Window witnesses for inert two-lane drawing events."""

from dataclasses import replace
from unittest import TestCase

from jstring import Inspector
from jstring.event_order import _Unknown
from jstring.interleavings import InterleavingContract, _search, describe
from jstring.structure import enclosing


class InterleavingWindows(TestCase):
    def test_public_contract(self):
        from evaluation.quality.window_cards import cards
        from jstring import Request

        first = next(cards())
        q = first["query"]
        t = q["target"]
        view = Inspector(q["files"])
        def ask(**extra):
            request = Request(t["file"], t["start"], t["end"], "interleavings", dict(q["contract"], **extra))
            return view.decide(request).to_dict()
        plain = ask()["answer"]["facts"]["interleavings"]
        result = ask(windowStart=0)["answer"]["facts"]["interleavings"]
        self.assertEqual(result.pop("window")["regions"], first["regions"])
        self.assertEqual(result, plain)
        for value in (None, True, -1, 11, "0", []):
            self.assertEqual(ask(windowStart=value)["reason"], "invalid_input")
        self.assertNotEqual(ask(windowStart=1)["reason"], "solved")

    def check_window(self, actions, selected, initial, start, expected):
        original = _search(actions, selected, initial)
        self.assertNotIn("window", original)
        answer = _search(actions, selected, initial, window_start=start)
        window = answer.pop("window")
        self.assertEqual(answer, original)
        self.assertEqual(window["startIndex"], start)
        self.assertEqual(window["regions"], expected)
        self.assertEqual([w["region"] for w in window["witnesses"]], expected)
        for witness in window["witnesses"]:
            self.replay(actions, selected, initial, start, witness)
        return answer

    def replay(self, actions, selected, initial, start, witness):
        # Replay against token owners directly, independently of the prefix masks.
        owners = list(initial)
        visits = [[], []]
        for time, lane in enumerate(witness["schedule"]):
            self.assertIn(lane, (1, 2))
            index = len(visits[lane - 1])
            self.assertLess(index, len(actions[lane - 1]))
            action = actions[lane - 1][index]
            if action > 0:
                self.assertEqual(owners[action - 1], 0)
                owners[action - 1] = lane
            elif action < 0:
                self.assertEqual(owners[-action - 1], lane)
                owners[-action - 1] = 0
            visits[lane - 1].append(time)
        self.assertEqual(witness["progress"], list(map(len, visits)))
        for lane, sequence in enumerate(actions, 1):
            at = len(visits[lane - 1])
            if at < len(sequence):
                self.assertGreater(sequence[at], 0)
                self.assertEqual(owners[sequence[at] - 1], 3 - lane)
        end, peer = selected
        if len(visits[0]) <= end or len(visits[1]) <= peer:
            region = "unobserved"
        elif visits[1][peer] < visits[0][start]:
            region = "before"
        elif visits[1][peer] < visits[0][end]:
            region = "inside"
        else:
            region = "after"
        self.assertEqual(witness["region"], region)

    def test_adjacent_endpoints_and_full_grid(self):
        all_regions = ["before", "inside", "after"]
        self.check_window(((0, 0), (0,)), (1, 0), (), 0, all_regions)
        result = self.check_window(((0,) * 12, (0,) * 12), (11, 5), (), 4, all_regions)
        self.assertLessEqual(result["states"], 2 * 13 ** 2)
        self.assertEqual(result["status"], "finish")

    def test_exclusive_brush_prevents_splicing_two_orders(self):
        result = self.check_window(((1, 0, 0, -1), (1, 0, -1)), (2, 1), (0,), 1,
                                   ["before", "after"])
        self.assertEqual(result["order"], "both")

    def test_initial_owners_force_peer_between_steps(self):
        self.check_window(((-1, 2), (1, -2)), (1, 0), (1, 2), 0, ["inside"])

    def test_unobserved_when_either_selected_event_is_blocked(self):
        result = self.check_window(((0, 1), (1,)), (1, 0), (0,), 0, ["unobserved"])
        self.assertEqual((result["status"], result["order"]), ("blocked", "unobserved"))
        self.assertEqual(len(result["witnesses"]), 2)

    def test_blocking_after_both_events_preserves_region(self):
        result = self.check_window(((0, 0, 1), (0, 1)), (1, 0), (0,), 0,
                                   ["before", "inside", "after"])
        self.assertEqual(result["status"], "blocked")

    def test_mixed_terminals(self):
        result = self.check_window(((1, -1, 0), (1,)), (2, 0), (0,), 0,
                                   ["inside", "after", "unobserved"])
        self.assertEqual(result["status"], "mixed")

    def test_index_validation(self):
        for bad in (-1, False, True, 0.0, "0", 1, 2):
            with self.subTest(start=bad), self.assertRaises(_Unknown):
                _search(((0, 0), (0,)), (1, 0), (), window_start=bad)
        with self.assertRaises(_Unknown):
            _search(((0,), (0,)), (0, 0), (), window_start=0)

    def test_contract_and_lane_cap(self):
        file = "Studio.js"
        steps = [f"dot{i}()" for i in range(13)]
        for count in (2, 13):
            source = "function draw(){" + ";".join(steps[:count]) + ";} function tint(){dab();}"
            view = Inspector({file: source})

            def event(text):
                offset = source.index(text)
                return view.evaluator.exact_node(file, offset, offset + len(text))

            lane = tuple((event(step), 0) for step in steps[:count])
            target, peer = lane[-1][0], event("dab()")
            contract = InterleavingContract(file, target, file, peer, (lane, ((peer, 0),)), ())
            args = view._ensure_flow(), file, target, view._unit(enclosing(target), "javascript")
            result = describe(*args, contract=replace(contract, window_start=0))
            if count == 13:
                self.assertFalse(result["complete"])
                self.assertNotIn("window", result)
                continue
            self.assertEqual(result["window"]["regions"], ["before", "inside", "after"])
            self.assertNotIn("window", describe(*args, contract=contract))
            invalid = describe(*args, contract=replace(contract, window_start=1))
            self.assertFalse(invalid["complete"])
            self.assertNotIn("window", invalid)
