"""Join predictions to Juliet template names and line annotations after inspection."""
from collections import Counter, defaultdict

from .probe import ARGUMENT, CATEGORIES, decisions, fingerprint
from .scenarios import family, scenario_groups, variant
from .scoring import Sample, score

MODELED = frozenset(CATEGORIES.values())
PROFILES = ("basic", "guarded")


def record(case, roots, observations) -> dict:
    """Emit a compact audit record. All positions are fixed before reading labels."""
    outcomes = {p: list(decisions(observations, p == "guarded")) for p in PROFILES}
    groups = scenario_groups(case, roots)
    labels = {location: key for key, locations in groups.items() for location in locations}
    if len(labels) != sum(map(len, groups.values())):
        raise ValueError("one method belongs to multiple scenarios")
    annotated = {(i, line) for i, f in enumerate(case.files) for line in f.lines}
    counts = Counter(cases=1, files=len(case.files), multiFile=int(len(case.files) > 1),
                     annotatedCases=int(bool(annotated)), annotatedLines=len(annotated),
                     labeledCases=int(bool(groups)), pairedCases=int("bad" in groups and len(groups) > 1))
    names = sorted(groups)
    probes = {key: [0, 0] for key in names}
    for o in observations:
        if o.site.rule != ARGUMENT:
            continue
        fixed = o.signal.startswith("fixed:")
        counts["arguments"] += 1
        counts["fixedArguments"] += fixed
        counts["fixedOnAnnotatedLine"] += fixed and (o.file, o.line) in annotated
        owner = labels.get((o.file, o.method))
        if owner:
            probes[owner][0] += 1
            probes[owner][1] += fixed
    # A counterfactual only. Never use "all arguments are fixed" to dismiss
    # a scenario in either score below.
    for key, (arguments, fixed) in probes.items():
        label = "Positive" if key == "bad" else "Negative"
        counts["scenarios" + label] += 1
        counts["withArguments" + label] += int(arguments > 0)
        counts["allFixed" + label] += int(arguments > 0 and arguments == fixed)
    counts["casesWithArguments"] = int(bool(counts["arguments"]))
    counts["casesWithFixed"] = int(bool(counts["fixedArguments"]))
    projected = {}
    for profile, items in outcomes.items():
        rows = {key: [0, 0, 0] for key in names}
        actions = Counter()
        overlap, retained = set(), set()
        counts[profile + "Sites"] = len(items)
        counts[profile + "Kept"] = sum(a.startswith("keep:") for _, a in items)
        for o, action in items:
            # Same-target projection for grading. Cross-category matches are
            # retained in the whole-corpus site counts above.
            if CATEGORIES[o.site.rule] != case.cwe:
                continue
            key = labels.get((o.file, o.method))
            if key is None:
                counts[profile + "Unassigned"] += 1
                continue
            kept = action.startswith("keep:")
            rows[key][0] += 1
            rows[key][1] += kept
            rows[key][2] += o.signal.startswith("keep:")
            actions[action] += 1
            point = (o.file, o.line)
            if key == "bad" and point in annotated:
                overlap.add(point)
                if kept:
                    retained.add(point)
        if case.cwe in MODELED:
            counts[profile + "Overlap"] = int(bool(overlap))
            counts[profile + "RetainedOverlap"] = int(bool(retained))
            counts[profile + "LostOverlapLines"] = len(overlap - retained)
            projected[profile] = {"scenarios": rows, "actions": dict(actions)}
    return {"number": case.number, "cwe": case.cwe, "variant": variant(case), "family": family(case),
            "counts": dict(counts), "siteSha256": fingerprint(observations), "profiles": projected}


def totals(records):
    by_cwe = defaultdict(Counter)
    overall = Counter()
    for row in records:
        overall.update(row["counts"])
        by_cwe[str(row["cwe"])].update(row["counts"])
    return {"total": dict(overall), "byCwe": {k: dict(v) for k, v in by_cwe.items()}}


def _cohort(r):
    if r["counts"]["multiFile"]:
        return "multiFile"
    if r["variant"] in {"21", "41", "42", "45"}:
        return "oneFileHelpers"
    return "local"


def summarize(records, profile):
    samples, point_only = [], []
    cohorts, annotated = defaultdict(list), defaultdict(list)
    actions = Counter()
    lost = []
    for r in records:
        if r["cwe"] not in MODELED:
            continue
        data = r["profiles"][profile]
        actions.update(data["actions"])
        for key, (raw, kept, point) in data["scenarios"].items():
            ident = f'{r["number"]}/{key}'
            args = (ident, r["cwe"], r["family"], r["variant"], key == "bad", raw)
            sample = Sample(*args, kept)
            samples.append(sample)
            point_only.append(Sample(*args, point))
            cohorts[_cohort(r)].append(sample)
            annotated["marked" if r["counts"]["annotatedCases"] else "unmarked"].append(sample)
            if sample.label and raw and not kept:
                lost.append(ident)
    result = score(samples)
    result.update(actions=dict(actions), lost=lost, pointOnly=score(point_only)["overall"],
                  byLayout={k: score(v)["overall"] for k, v in cohorts.items()},
                  byAnnotation={k: score(v)["overall"] for k, v in annotated.items()})
    return result
