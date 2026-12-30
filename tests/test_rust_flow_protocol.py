"""Exercise the v2 bridge using a drawing graph and an in-process ABI stub."""
import ctypes
import unittest
from unittest.mock import patch

from evaluation.quality.rust_flow import pilot


def span(start, end):
    return {"byteOffset": {"start": start, "end": end}}


class RustFlowProtocol(unittest.TestCase):
    def setUp(self):
        self.blocks = [dict(id=7, line=1, **span(0, 10)), dict(id=9, line=2, **span(10, 20))]
        self.graph = dict(complete=True, reasons=[], blocks=self.blocks, edges=[{"from": 7, "to": 9}])
        self.variables = [
            dict(name="radius", declaration=span(0, 1), reads=[span(12, 13)], writes=[span(2, 3)]),
            dict(name="color", declaration=span(1, 2), reads=[span(14, 15)], writes=[]),
        ]
        self.symbols = dict(complete=True, reasons=[], symbols=self.variables)
        self.run = self.enterContext(patch.object(pilot, "_native")).return_value

    def test_solved(self):
        def solve(pointer, count, address, capacity):
            words = (ctypes.c_uint32 * count).from_address(pointer)
            self.assertEqual(list(words), [
                1, 1, 2, 2, 7, 0, 10, 9, 10, 20,
                1, 12, 13, 1, 2, 3, 1, 14, 15, 0, 1, 7, 9,
            ])
            result = bytes([0, 1, 0, 1, 1, 2, 0, 1,
                            2, 0, 1, 0, 2, 0, 1, 0])
            self.assertEqual(capacity, 24)
            ctypes.memmove(address, result, len(result))
            return len(result) << 32

        self.run.side_effect = solve
        expected = dict(complete=True, reasons=[], blocks=[
            dict(self.blocks[0], reads=[], writes=[0], liveIn=[1], liveOut=[0, 1]),
            dict(self.blocks[1], reads=[0, 1], writes=[], liveIn=[0, 1], liveOut=[]),
        ], variables=[
            dict(id=0, name="radius", declaration=span(0, 1)),
            dict(id=1, name="color", declaration=span(1, 2)),
        ])
        self.assertEqual(pilot.observe(self.symbols, self.graph),
                         pilot.Outcome(pilot.State.SOLVED, "fixed_point", expected))
        self.assertEqual(pilot.liveness(self.symbols, self.graph), expected)

    def test_invalid_masks(self):
        for data, code in [
            ([], "missing_mask"),
            ([0, 0, 0, 0, 0, 0, 0], "missing_mask"),
            ([3, 0, 1, 2], "mask_length"),
            ([0, 0, 0, 2, 0], "mask_length"),
            ([2, 0, 0], "variable_id"),
            ([2, 1, 0], "variable_id"),
            ([1, 2], "variable_id"),
            ([2, 0, 255], "variable_id"),
            ([0] * 9, "trailing_result"),
        ]:
            with self.subTest(data=data):
                with self.assertRaises(pilot.SolverFault) as error:
                    pilot._decode(self.blocks, self.variables, memoryview(bytes(data)))
                self.assertEqual(error.exception.code, code)

    def test_non_boolean_readiness(self):
        for value in (1, 0, None, "false"):
            for inputs in (self.symbols, self.graph):
                with self.subTest(value=value, symbols=inputs is self.symbols):
                    with patch.dict(inputs, complete=value), self.assertRaises(pilot.SolverFault) as error:
                        pilot.observe(self.symbols, self.graph)
                    self.assertEqual(error.exception.code, "readiness")
        self.run.assert_not_called()

    def test_invalid_words(self):
        for value in (-1, 2**32, 1.5):
            with self.subTest(value=value), self.assertRaises(pilot.SolverFault) as error:
                pilot._solve([value], 0)
            self.assertEqual(error.exception.code, "input_word")
        self.run.assert_not_called()

    def test_incomplete_inputs(self):
        def stop(pointer, count, address, capacity):
            self.assertEqual(list((ctypes.c_uint32 * count).from_address(pointer)), [1, 0])
            return 1

        self.run.side_effect = stop
        for symbols, graph in [(False, True), (True, False), (False, False)]:
            with self.subTest(symbols=symbols, graph=graph):
                outcome = pilot.observe(dict(complete=symbols, reasons=["bindings", "partial"]),
                                        dict(complete=graph, reasons=["partial", "flow"]))
                self.assertEqual(outcome, pilot.Outcome(
                    pilot.State.UNSUPPORTED, "prerequisites",
                    dict(complete=False, blocks=[], variables=[], reasons=[
                        "bindings", "partial", "flow", "requires complete local bindings and control flow",
                    ]),
                ))

    def test_size_limit_sends_only_header(self):
        def stop(pointer, count, address, capacity):
            self.assertEqual(list((ctypes.c_uint32 * count).from_address(pointer)), [1, 1, 513, 2])
            return 3

        self.run.side_effect = stop
        outcome = pilot.observe(self.symbols, dict(self.graph, blocks=[{}] * 513))
        self.assertEqual(outcome, pilot.Outcome(
            pilot.State.EXHAUSTED, "size",
            dict(complete=False, reasons=["liveness size limit exceeded"], blocks=[], variables=[]),
        ))

    def test_status_mismatch(self):
        for symbols, statuses in [
            (dict(self.symbols, complete=False), (0, 2, 3, 4, 5)),
            (dict(self.symbols, symbols=[{}] * 129), (0, 1, 2, 4, 5)),
            (self.symbols, (1, 3)),
        ]:
            for status in statuses:
                with self.subTest(status=status, complete=symbols["complete"], count=len(symbols["symbols"])):
                    self.run.return_value = status
                    with self.assertRaises(pilot.SolverFault) as error:
                        pilot.observe(symbols, self.graph)
                    self.assertEqual(error.exception.code, "status_mismatch")

    def test_modeled_stops(self):
        for status, state, code in [
            (2, pilot.State.UNSUPPORTED, "unmapped_access"),
            (4, pilot.State.EXHAUSTED, "location_work"),
            (5, pilot.State.EXHAUSTED, "iterations"),
        ]:
            with self.subTest(status=status):
                self.run.return_value = status
                outcome = pilot.observe(self.symbols, self.graph)
                self.assertEqual((outcome.state, outcome.code), (state, code))
                self.assertFalse(outcome.report["complete"])
                self.assertTrue(outcome.report["reasons"])
                self.assertEqual(outcome.report["blocks"], [])
                self.assertEqual(outcome.report["variables"], [])

    def test_faults_propagate_through_historical_interface(self):
        for raw, code in [
            (101, "version"), (109, "readiness"), (999, "unknown_status"),
            (25 << 32, "output_length"), ((1 << 32) | 2, "output_length"),
            ((1 << 32) | 4, "output_length"), (0, "missing_mask"),
        ]:
            with self.subTest(raw=raw):
                self.run.return_value = raw
                with self.assertRaises(pilot.SolverFault) as error:
                    pilot.liveness(self.symbols, self.graph)
                self.assertEqual(error.exception.code, code)
