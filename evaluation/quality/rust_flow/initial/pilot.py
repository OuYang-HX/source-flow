"""FFI adapter for a trusted, locally built liveness experiment.

This file and its library are intentionally outside the installed package.
No file path, symbol name, source text or serialized Python object crosses
the native boundary. Only numeric block ids, byte spans and edges are sent.
"""
from array import array
from ctypes import CDLL, c_size_t, c_uint32, c_void_p
from pathlib import Path
import sys

_SUFFIX = ".dll" if sys.platform == "win32" else ".dylib" if sys.platform == "darwin" else ".so"
_LIB = CDLL(str(Path(__file__).resolve().with_name("typed"+_SUFFIX)))
_RUN = _LIB.source_flow_v1
_RUN.argtypes = (c_void_p, c_size_t, c_void_p, c_size_t)
_RUN.restype = c_uint32
if array("I").itemsize != 4:
    raise RuntimeError("this experiment requires a native 32-bit unsigned int")

_STOPS = {
    1: "requires complete local bindings and control flow",
    2: "local access outside modeled blocks",
    3: "liveness size limit exceeded",
    4: "liveness location limit exceeded",
    5: "liveness iteration limit exceeded",
}
_FAULTS = {101:"version", 102:"truncated", 103:"trailing", 104:"block id", 105:"range",
           106:"output size", 107:"buffer", 108:"panic"}


class SolverFault(RuntimeError):
    """The bridge or its caller broke an invariant. Never a finding or a successful result."""


def _solve(data, capacity):
    words = array("I", data)
    output = array("B", [0]) * max(capacity, 1)
    pointer, count = words.buffer_info()
    address, size = output.buffer_info()
    status = _RUN(pointer, count, address, size)
    if status and status not in _STOPS:
        raise SolverFault(_FAULTS.get(status, "unrecognized status"))
    return status, memoryview(output)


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


def liveness(symbols, graph):
    if symbols["complete"] and graph["complete"]:
        blocks, declarations = graph["blocks"], symbols["symbols"]
        data = _encode(blocks, declarations, graph["edges"])
        size = 4*len(blocks)*(1+len(declarations)) if len(data)>4 else 0
        status, buf = _solve(data, size)
    else:
        status, buf = _solve([1, 0], 0)
    if status:
        reasons = list(dict.fromkeys(symbols["reasons"] + graph["reasons"]))
        return dict(complete=False, reasons=[*reasons, _STOPS[status]], blocks=[], variables=[])

    variables = [dict(id=i, name=s["name"], declaration=s["declaration"]) for i,s in enumerate(declarations)]
    result = []
    cursor = 0
    for block in blocks:
        row = dict(id=block["id"], line=block["line"], byteOffset=block["byteOffset"])
        for field in ("reads", "writes", "liveIn", "liveOut"):
            n = buf[cursor]
            cursor += 1
            if n>len(variables) or cursor+n>len(buf):
                raise SolverFault("malformed result")
            row[field] = buf[cursor:cursor+n].tolist()
            cursor += n
        result.append(row)
    return dict(complete=True, reasons=[], blocks=result, variables=variables)
