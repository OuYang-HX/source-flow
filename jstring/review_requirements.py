"""Replay an internal negative precondition certificate in forward order."""
import re

from .review_inputs import _site
from .review_queue import _clear, _rows


def _valid_site(site, path, end):
    return _site(site) and site["file"]==path and site["byteOffset"]["end"]<=end


def _table(rows):
    if type(rows) is not list or not 1<=len(rows)<=16:
        return None
    width = None
    for table in rows:
        if type(table) is not list or len(table) not in (1,2):
            return None
        for group in table:
            if type(group) is not list or not 1<=len(group)<=8:
                return None
            if width is None:
                width = len(group)
            if len(group)!=width or any(type(s) is not int or not 0<=s<width for s in group):
                return None
    return width


def check(f, side, path):
    if f.get("comparison")=="present":
        return "match",None
    if f.get("comparison")!="absent":
        return "unknown",None
    fail = "unverified",None
    target,params = f.get("site"),f.get("parameters")
    n,seen,excluded = f.get("inputs"),f.get("reached"),f.get("excluded")
    tables,allowed,start = f.get("transitions"),f.get("allowed"),f.get("initial")
    steps,policy = f.get("events"),f.get("policy")
    width = _table(tables)
    if (not _site(target) or target["file"]!=path or target["byteOffset"]!=side.get("byteOffset")
            or type(params) is not list or len(params)>6 or type(n) is not int or n!=1<<len(params)
            or not _rows(seen,n) or not _rows(excluded,n) or sorted(seen+excluded)!=list(range(n))
            or f.get("violations")!=[] or not width or not _rows(allowed,width) or not allowed
            or type(start) is not int or not 0<=start<width or type(steps) is not list or len(steps)>64
            or type(f.get("eventCount")) is not int or f["eventCount"]!=len(steps)
            or type(policy) is not str or len(policy)!=64 or not re.fullmatch("[a-f0-9]+",policy)):
        return fail
    limit = target["byteOffset"]["start"]
    last = 0
    for slot in params:
        if not _valid_site(slot,path,limit) or slot["byteOffset"]["start"]<last:
            return fail
        last = slot["byteOffset"]["end"]
    # Deliberately use individual forward traces, independent of the
    # solver's backwards state preimages and its bit-mask implementation.
    states = {k:start for k in seen}
    positions = dict.fromkeys(seen,last)
    sites = set()
    for step in steps:
        if not _clear(step):
            return fail
        action,site = step.get("action"),step.get("site")
        off,on = step.get("off"),step.get("on")
        if (type(action) is not int or not 0<=action<len(tables) or not _valid_site(site,path,limit)
                or not _rows(off,n) or not _rows(on,n) or not (on or off)
                or (len(tables[action])==1 and on) or site["byteOffset"]["start"] in sites):
            return fail
        sites.add(site["byteOffset"]["start"])
        for index,group in enumerate((off,on)):
            for k in group:
                if k not in states or positions[k]>site["byteOffset"]["start"]:
                    return fail
                positions[k] = site["byteOffset"]["end"]
                states[k] = tables[action][index][states[k]]
    if any(state not in allowed for state in states.values()):
        return fail
    return None,(policy,tables,allowed,start)
