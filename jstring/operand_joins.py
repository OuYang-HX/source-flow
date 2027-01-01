"""Short reconverging branches that write individual local components.

Each arm carries only its last write per object and position. No heap copy
or enumeration of combinations across successive diamonds is necessary.
"""
from dataclasses import dataclass

from .decision_errors import Exhausted, Unsupported
from .guards import _strip


@dataclass(frozen=True, slots=True)
class Choice:
    values: tuple
    conditions: tuple
    write_on_true: tuple[bool, ...] = ()


def _need(ok):
    if not ok:
        raise Unsupported("expected two straight-line arms of local component writes")


def _path(prefix, start):
    result = []
    seen = set()
    block = start
    while block not in seen and len(result) <= 16:
        seen.add(block)
        result.append(block)
        prefix.query.spend()
        edges = prefix.ir.succ[block]
        if len(edges) != 1 or edges[0][1] != "next":
            break
        block = edges[0][0]
    return result


def _writes(prefix, blocks):
    result = {}
    for block in blocks:
        _need(prefix.ir.blocks[block]["kind"] == "statement")
        for ins in prefix.ir.code[block]:
            prefix.query.spend()
            obj, key, value = prefix.store(ins)
            result[id(obj), key] = obj, value
    return result


def _merge(guard, left, right):
    if left is None or right is None:
        raise Unsupported("missing prior value on a component branch")
    # Only one arm can inherit the old choice. The other is a direct
    # write. Two new writes kill the earlier choice and its guards.
    if isinstance(left, Choice):
        _need(not isinstance(right, Choice))
        prior, positive, values = left, False, (*left.values, right)
    elif isinstance(right, Choice):
        prior, positive, values = right, True, (left, *right.values)
    else:
        _need(left != right)
        return Choice((left, right), (guard,))
    if len(prior.conditions) >= 8:
        raise Exhausted("component alternative limit exceeded")
    # Preserve true-before-false value edges and newest-first test edges.
    return Choice(values, (guard, *prior.conditions), (positive, *prior.write_on_true))


def join(prefix, block, test):
    edges = prefix.ir.succ[block]
    _need(prefix.ir.blocks[block]["kind"] == "branch" and len(prefix.ir.code[block]) == 1
          and len(edges) == 2 and {kind for _, kind in edges} == {"true", "false"})
    guard = _strip(test)
    prefix.check(guard)
    paths = {kind: _path(prefix, target) for target, kind in edges}
    yes, no = paths["true"], paths["false"]
    shared = set(no)
    stop = next((i for i in yes if i in shared), None)
    if stop is None and max(len(yes), len(no)) > 16:
        raise Exhausted("component branch span exceeded")
    _need(stop is not None and stop != block)
    a, b = _writes(prefix, yes[:yes.index(stop)]), _writes(prefix, no[:no.index(stop)])
    for token in dict.fromkeys((*a, *b)):
        obj, _ = a.get(token) or b[token]
        key = token[1]
        if key not in obj.cells and len(obj.cells) >= 64:
            raise Exhausted("component write limit exceeded")
        initial = obj.cells.get(key)
        # True, false, and the condition in that order for a single join.
        obj.cells[key] = _merge(guard, a[token][1] if token in a else initial,
                                b[token][1] if token in b else initial)
    return stop
