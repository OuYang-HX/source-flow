"""Reuse the pinned Number population to isolate expression-local limits."""
from . import fact_cost as cost, number_probe as prior
from .replay import _check, _json
from .scaling import HERE

ROOT = HERE / "results" / "sienna"
RULE = prior.RULE
OLD = dict(prior.NEW)
NEW = dict(OLD, budget="subtree")
TIMER = cost.Comparison(prior.TIMER.fact, OLD, NEW)
legacy = prior.legacy
workload = prior.workload


def _control(packet):
    return dict(packet, answers={key: [rows[1]] for key, rows in packet["answers"].items()})


def _measure(name, source, sites, old):
    """Interleave both modes in both orders. Include repeated byte ranges."""
    options = (OLD, NEW)
    rows = prior._run(name, source, sites, options, False)
    _check(_json(rows) == _json(prior._run(name, source, sites, options, True)),
           "order-dependent numerical answer")
    for key, (left, _) in rows.items():
        _check(_json([left]) == _json(old[key]), "different expression-mode decision")
    return rows


def capture(binary, root, *, baseline=False):
    from . import number_study
    packet = prior.capture(binary, root)
    _check(_json(packet) == _json(number_study.raw()), "prior decisions changed")
    control = _control(packet)
    if baseline:
        return control
    index, selected = prior._validate(packet)
    rows = {}
    for name, sites in selected.items():
        source = prior._read(root, index[name]).decode("utf-8")
        rows.update(_measure(name, source, sites, control["answers"]))
    return dict(control, answers=rows)


def score(packet):
    from . import number_study
    _check(_json(legacy(packet)) == _json(_control(number_study.raw())),
           "different population or baseline")
    return prior.score(packet)
