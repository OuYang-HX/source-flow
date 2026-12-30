"""Checked, opt-in interface to the Rust block liveness experiment.

Only graphs produced by the trusted host pass into this local library.
No code from the analyzed source is executed. Loading the bridge is explicit.
"""
from array import array
from ctypes import CDLL, c_size_t, c_uint64, c_void_p
from enum import Enum
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
import sys
from typing import NamedTuple


class State(Enum):
    SOLVED = "solved"
    UNSUPPORTED = "unsupported"
    EXHAUSTED = "exhausted"


class Outcome(NamedTuple):
    state: State
    code: str
    report: dict


class SolverFault(RuntimeError):
    """The bridge or its caller broke an invariant. No analysis result exists."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


_STOPS = {
    1: (State.UNSUPPORTED, "prerequisites", "requires complete local bindings and control flow"),
    2: (State.UNSUPPORTED, "unmapped_access", "local access outside modeled blocks"),
    3: (State.EXHAUSTED, "size", "liveness size limit exceeded"),
    4: (State.EXHAUSTED, "location_work", "liveness location limit exceeded"),
    5: (State.EXHAUSTED, "iterations", "liveness iteration limit exceeded"),
}
_FAULTS = {101: "version", 102: "truncated", 103: "trailing", 104: "block_id", 105: "invalid_range",
           106: "output_size", 107: "buffer", 108: "panic", 109: "readiness"}


@lru_cache(maxsize=1)
def _native():
    if array("I").itemsize != 4:
        raise SolverFault("word_size")
    suffix = ".dll" if sys.platform == "win32" else ".dylib" if sys.platform == "darwin" else ".so"
    try:
        lib = CDLL(str(Path(__file__).resolve().with_name("typed"+suffix)))
        run = lib.source_flow_v2
    except (OSError, AttributeError) as exc:
        raise SolverFault("native_library") from exc
    run.argtypes = (c_void_p, c_size_t, c_void_p, c_size_t)
    run.restype = c_uint64
    return run


def _solve(data, capacity):
    try:
        words = array("I", data)
    except (TypeError, OverflowError) as exc:
        raise SolverFault("input_word") from exc
    output = array("B", [0]) * max(capacity, 1)
    pointer, count = words.buffer_info()
    address, size = output.buffer_info()
    raw = _native()(pointer, count, address, size)
    status, written = raw & 0xffff_ffff, raw >> 32
    if status and status not in _STOPS:
        raise SolverFault(_FAULTS.get(status, "unknown_status"))
    if written > capacity or status and written:
        raise SolverFault("output_length")
    return status, memoryview(output)[:written]


def _encode(blocks, declarations, edges):
    data = [1, 1, len(blocks), len(declarations)]
    if len(blocks)>512 or len(declarations)>128:
        return data
    append = data.append
    for block in blocks:
        pos = block["byteOffset"]
        append(block["id"])
        append(pos["start"])
        append(pos["end"])
    for symbol in declarations:
        for key in ("reads", "writes"):
            events = symbol[key]
            append(len(events))
            for event in events:
                span = event["byteOffset"]
                append(span["start"])
                append(span["end"])
    append(len(edges))
    for edge in edges:
        append(edge["from"])
        append(edge["to"])
    return data


def _decode(blocks, declarations, buf):
    variables = [dict(id=i, name=s["name"], declaration=s["declaration"]) for i,s in enumerate(declarations)]
    result = []
    cursor = 0
    for block in blocks:
        row = dict(id=block["id"], line=block["line"], byteOffset=block["byteOffset"])
        for field in ("reads", "writes", "liveIn", "liveOut"):
            if cursor >= len(buf):
                raise SolverFault("missing_mask")
            n = buf[cursor]
            cursor += 1
            if n > len(variables) or cursor+n > len(buf):
                raise SolverFault("mask_length")
            ids = buf[cursor:cursor+n].tolist()
            if ids and (ids[-1] >= len(variables) or any(a >= b for a,b in pairwise(ids))):
                raise SolverFault("variable_id")
            row[field] = ids
            cursor += n
        result.append(row)
    if cursor != len(buf):
        raise SolverFault("trailing_result")
    return dict(complete=True, reasons=[], blocks=result, variables=variables)


def observe(symbols: dict, graph: dict) -> Outcome:
    if type(symbols["complete"]) is not bool or type(graph["complete"]) is not bool:
        raise SolverFault("readiness")
    if symbols["complete"] and graph["complete"]:
        blocks, declarations = graph["blocks"], symbols["symbols"]
        data = _encode(blocks, declarations, graph["edges"])
        oversized = len(data) == 4
        size = 0 if oversized else 4*len(blocks)*(1+len(declarations))
        status, buf = _solve(data, size)
        if (status == 3) != oversized or status == 1:
            raise SolverFault("status_mismatch")
    else:
        status, buf = _solve([1, 0], 0)
        if status != 1:
            raise SolverFault("status_mismatch")
    if status:
        state, code, why = _STOPS[status]
        reasons = list(dict.fromkeys(symbols["reasons"]+graph["reasons"]))
        report = dict(complete=False, reasons=[*reasons, why], blocks=[], variables=[])
        return Outcome(state, code, report)
    return Outcome(State.SOLVED, "fixed_point", _decode(blocks, declarations, buf))


def liveness(symbols, graph):
    """Historical interface for the frozen benchmark. Faults propagate."""
    return observe(symbols, graph).report
