"""Pair an unchanged integer projection when a same-line WHERE was edited."""
from collections import Counter


def _prefix(site,files):
    if site.language!="sql" or not site.facts or not site.digest:
        return None
    fact = site.facts.get("guarded_range",{})
    if not fact.get("complete") or "projection" not in fact:
        return None
    # A solved projection proves there is a single SELECT with one term and
    # one source relation. Require identical bytes through the relation alias.
    src = files[site.file]
    if "whereSite" in fact:
        stop = fact["whereSite"]["byteOffset"]["start"]
        if site.match[1]>stop:
            return None
        return src[:stop].rstrip()
    return src.rstrip().removesuffix(b";").rstrip()


def pair(new,by_position,pairs,used,before,after):
    counts = Counter(s.location() for s in new if s.language=="sql")
    for site in new:
        if site.language!="sql" or site in pairs or counts[site.location()]!=1:
            continue
        old = by_position.get(site.location())
        if old is None or old in used:
            continue
        prefix = _prefix(site,after)
        if prefix and prefix==_prefix(old,before):
            pairs[site] = old,"scope"
            used.add(old)
