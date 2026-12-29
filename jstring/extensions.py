"""Which new high bits an explicit widening conversion supplies.

A sign-extending conversion of a nonnegative integer adds zero bits. Distinguish
the conversion rule, the possible source sign bits, and the added-bit values.
The input may be a conservative union of intervals, not witnessed executions.
"""
from __future__ import annotations

from .conversions import _require
from .structure import position


def _classify(ranges, threshold, negative):
    if negative:
        any_bit = any(low < 0 for low, _ in ranges)
        all_bits = all(high < 0 for _, high in ranges)
    else:
        any_bit = any(high >= threshold for _, high in ranges)
        all_bits = all(low >= threshold for low, _ in ranges)
    return "all" if all_bits else "some" if any_bit else "none"


def project(node, conversion):
    result = dict(kind="integer-extension", complete=False, reasons=[], **position(node))
    if not conversion["complete"]:
        result["reasons"] = list(conversion["reasons"])
        return result
    try:
        source = conversion.get("source")
        target = conversion["target"]
        _require(source and source["bits"] < target["bits"], "expected a widening conversion of a typed value")
        inputs = conversion["input"]
        if "values" in inputs:
            intervals = [(int(n), int(n)) for n in inputs["values"]]
        else:
            intervals = [(int(row["lower"]), int(row["upper"])) for row in inputs["intervals"]]
        _require(intervals and all(int(source["lower"]) <= a <= b <= int(source["upper"])
                                   for a, b in intervals), "unproven operand range")
        sign = source["signed"]
        top = _classify(intervals, 1 << (source["bits"] - 1), sign)
        result.update(complete=True, fromBits=source["bits"], toBits=target["bits"],
                      sourceSigned=sign, targetSigned=target["signed"], extension="sign" if sign else "zero",
                      sourceHighBit=top, highOnes=top if sign else "none",
                      preservation=conversion["preservation"], evidence=conversion["evidence"])
    except ValueError as exc:
        result["reasons"] = [str(exc)]
    return result
