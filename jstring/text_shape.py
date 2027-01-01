"""Positional counts over finite, path-correlated text choices.

Compute a Boolean observation per arriving row while strings are private.
This asks only about the chosen symbol under the supplied input model.
"""
from __future__ import annotations

from . import return_text
from .text_choices import _row_ids

REGIONS = ("any", "leading", "trailing", "interior")


def symbol(value):
    return type(value) is str and len(value) == 1 and not 0xD800 <= ord(value) <= 0xDFFF


def count(text, mark, region):
    if region == "leading":
        return len(text) - len(text.lstrip(mark))
    if region == "trailing":
        return len(text) - len(text.rstrip(mark))
    if region == "interior":
        text = text.strip(mark)
    return text.count(mark)


class _Observation:
    def __init__(self, contract):
        self.contract = contract

    def record(self, data, values):
        region = self.contract["region"]
        mark = self.contract["symbol"]
        minimum = self.contract["minimum"]
        matching = 0
        reached = 0
        for text, mask in values.items():
            reached |= mask
            if count(text, mark, region) >= minimum:
                matching |= mask
        for j, axis in enumerate(data["parameters"]):
            step = 1 << j
            # Both rows must reach the observation. A change of reachability
            # is already tracked on its own axis by the underlying solver.
            pairs = reached & (reached >> step) & (matching ^ (matching >> step))
            axis["changesMatch"] = any(not row & step for row in _row_ids(pairs))
        data.update(matching=list(_row_ids(matching)), other=list(_row_ids(reached ^ matching)),
                    comparison="unreachable" if not reached else "present" if matching else "absent")


def _public(data):
    data.update(kind="text-shape", scope="composed-text")
    data.pop("groups")
    data.setdefault("matching", [])
    data.setdefault("other", [])
    data["assumptions"].append("counts of a single Unicode scalar, without normalization or decoding by a receiver")
    return data


def unknown(reason=None):
    return _public(return_text.unknown(reason))


def describe(flow, file, node, unit, *, contract):
    answer = return_text.describe(flow, file, node, unit, alignment=_Observation(contract),
                                  observe_argument=True)
    if unit.lang == "go":
        answer["assumptions"].append("an unbound final destination accepts the selected single string argument")
    # No selected values, intermediate strings or spellings of identifiers.
    answer.update(region=contract["region"], minimum=contract["minimum"], symbol=contract["symbol"])
    return _public(answer)
