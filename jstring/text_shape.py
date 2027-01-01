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
    def record(self, data, values):
        self.values = values

    def apply(self, data, contract):
        region = contract["region"]
        mark = contract["symbol"]
        minimum = contract["minimum"]
        self.project(data, lambda text: count(text, mark, region) >= minimum)

    def project(self, data, predicate):
        matching = 0
        reached = 0
        for text, mask in self.values.items():
            reached |= mask
            if predicate(text):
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


def partition(flow, file, node, unit, _plans, local_helpers=False, transforms=False, *, common_literals=False):
    key = file, node, local_helpers, transforms
    if common_literals:
        key += ("common-literals",)
    saved = _plans.pop(key, None) if _plans is not None else None
    if saved is None:
        observe = _Observation()
        if unit.lang in ("c", "cpp", "rust") and not (local_helpers or transforms):
            from .native_text_choices import describe as native
            base = native(flow,file,node,unit,observe,common_literals=common_literals)
        else:
            base = return_text.describe(flow, file, node, unit, alignment=observe, observe_argument=True,
                                        local_helpers=local_helpers, transforms=transforms, common_literals=common_literals)
    else:
        base, observe = saved
    answer = base
    if base["complete"]:
        if _plans is not None and (saved is not None or sum(map(len, observe.values)) <= 8192):
            if len(_plans) >= 4:
                _plans.pop(next(iter(_plans)))
            _plans[key] = base, observe
            # The standard contract boundary detaches the entire public
            # result. Only fields modified below need copying at this point.
            answer = dict(base, parameters=[p.copy() for p in base["parameters"]],
                          assumptions=list(base["assumptions"]))
    if unit.lang == "go":
        answer["assumptions"].append("an unbound final destination accepts the selected single string argument")
    return answer, observe


def describe(flow, file, node, unit, *, contract, _plans=None, local_helpers=False, transforms=False):
    answer, observe = partition(flow, file, node, unit, _plans, local_helpers, transforms)
    if answer["complete"]:
        observe.apply(answer, contract)
    # No selected values, intermediate strings or spellings of identifiers.
    answer.update(region=contract["region"], minimum=contract["minimum"], symbol=contract["symbol"])
    return _public(answer)
