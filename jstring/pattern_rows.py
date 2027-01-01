"""Compare each reaching source pattern to a supplied whole-language contract."""
from .decision_errors import Exhausted, Unsupported
from .pattern_product import Budget, STATES, compare
from .shape_schema import digest
from .text_choices import _row_ids

NOTE = ("source patterns use the supplied whole-word dialect on Unicode scalars, dot excludes LF, "
        "two directed language differences per arriving pattern, no target library inferred")


def _changes(excess,missing,relation):
    return excess if relation=="excess" else missing if relation=="missing" else excess|missing


def describe(data,values,options):
    budget = Budget()
    if len(values)>128:
        raise Exhausted("too many distinct reaching patterns")
    spec = options["expected"]
    direction = options["relation"]
    groups = []
    extra = missing = reached = 0
    for actual,rows in values.items():
        if not rows:
            continue
        try:
            more,less = compare(actual,spec["pattern"],dialect=spec["kind"],budget=budget)
        except Exhausted:
            raise
        except ValueError as issue:
            raise Unsupported("unsupported source pattern or pattern limit exceeded") from issue
        groups.append(dict(rows=list(_row_ids(rows)),excessLength=more,missingLength=less))
        reached |= rows
        if more is not None:
            extra |= rows
        if less is not None:
            missing |= rows
    diff = _changes(extra,missing,direction)
    data.update(complete=True,status="solved",reasons=[],relation=direction,actualKind="source-pattern",
                expectedKind=spec["kind"],excessRows=list(_row_ids(extra)),missingRows=list(_row_ids(missing)),
                comparison="unreachable" if not reached else "present" if diff else "absent",
                disputed=list(_row_ids(diff)),languages=groups,policyTag=digest(options))
    data["assumptions"].append(NOTE)
    data["evidenceTag"] = digest(data)
    return data


def check(f,size,common):
    from .review_queue import _rows
    bad = "unverified",None
    groups = f.get("languages")
    if (f.get("expectedKind") not in ("pattern","counted") or NOTE not in f["assumptions"]
            or type(groups) is not list or not 1<=len(groups)<=128
            or f.get("disputed")!=[] or type(f.get("policyTag")) is not str
            or not all(_rows(f.get(k),size) for k in ("excessRows","missingRows","excluded"))
            or ("literals" in f)!=(common in f["assumptions"])
            or ("literals" in f and (f["scope"]!="composed-text" or f["literals"]!="common"))
            or any(k in f for k in ("rewrites","hierarchies","forms","actualRows","expectedRows"))):
        return bad
    seen,extra,missing = set(f["excluded"]),set(),set()
    for group in groups:
        if (type(group) is not dict or group.keys()!={"rows","excessLength","missingLength"}
                or not group["rows"] or not _rows(group["rows"],size) or not seen.isdisjoint(group["rows"])):
            return bad
        seen.update(group["rows"])
        for field,marked in (("excessLength",extra),("missingLength",missing)):
            length = group[field]
            if length is not None:
                if type(length) is not int or not 0<=length<STATES:
                    return bad
                marked.update(group["rows"])
    if (len(seen)!=size or sorted(extra)!=f["excessRows"] or sorted(missing)!=f["missingRows"]
            or _changes(extra,missing,f["relation"])
            or digest({k:v for k,v in f.items() if k!="evidenceTag"})!=f.get("evidenceTag")):
        return bad
    return None,("source-pattern",f["scope"],f.get("nulls"),f["relation"],f["expectedKind"],f["policyTag"])
