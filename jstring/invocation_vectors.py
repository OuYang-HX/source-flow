"""Joint choices for all formal reads that belong to one caller segment."""
from .decision_errors import Exhausted

MAX_CASES = 64


class _Choose(Exception):
    """Encountered only when a visited branch needs a fresh invocation."""


def incoming(edges, binding):
    # Each segment has an ordered group of invocation ids. The first id
    # uniquely identifies that group, even if the same source occurs again.
    if len(edges) == 1:
        return edges[0]
    group = edges[0]["invocation"]
    if group not in binding:
        raise _Choose(group, len(edges))
    return edges[binding[group]]


def vectors(model, roots, label):
    """Expand only the groups which this binding actually reaches."""
    pending = [{}]
    count = 0
    while pending:
        binding = pending.pop()
        try:
            forms = model.forms(binding, roots)
        except _Choose as choice:
            group, size = choice.args
            if count + len(pending) + size > MAX_CASES:
                raise Exhausted(label + " caller limit exceeded")
            model.spend(size)
            pending.extend({**binding, group: i} for i in reversed(range(size)))
            continue
        count += 1
        yield forms
