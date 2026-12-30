"""Entry rows that reach any of a set of explicitly designated terminals."""
from .required_calls import _analyze


def describe(scope, caller, targets):
    assumption = "normal evaluation and return, designated targets are side-effect-free terminals"
    result, rows, reached = _analyze(scope, caller, targets, "component-paths", assumption)
    return report(scope, targets, result, rows, reached)


def report(scope, targets, result, rows, reached):
    by_target = {target: set() for target in sorted(targets)}
    sites = []
    for target, site in reached:
        if target in by_target:
            by_target[target].update(site["rows"])
            sites.append(site)
    members = [dict(target=scope._at(target), rows=sorted(inputs)) for target, inputs in by_target.items()]
    return dict(result, status="deviation" if rows else "conforms", rows=rows, members=members, sites=sites)
