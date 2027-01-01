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
    return _replay(f,side,path)


def _replay(f,side,path):
    fail = "unverified",None
    target,params = f.get("site"),f.get("parameters")
    n,seen,excluded = f.get("inputs"),f.get("reached"),f.get("excluded")
    tables,allowed,start = f.get("transitions"),f.get("allowed"),f.get("initial")
    steps,policy = f.get("events"),f.get("policy")
    width = _table(tables)
    if (not _site(target) or target["file"]!=path or target["byteOffset"]!=side.get("byteOffset")
            or type(params) is not list or len(params)>6 or type(n) is not int or n!=1<<len(params)
            or not _rows(seen,n) or not _rows(excluded,n) or sorted(seen+excluded)!=list(range(n))
            or not _rows(f.get("violations"),n) or not width or not _rows(allowed,width) or not allowed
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
    ranks = None
    if any(k in f for k in ("helpers","frames","entry","callCount")):
        from .review_event_paths import schedule
        ranks = schedule(f,path,seen)
        if ranks is None:
            return fail
        last = 0
    positions = dict.fromkeys(seen,last)
    sites = set()
    for i,step in enumerate(steps):
        if not _clear(step):
            return fail
        action,site = step.get("action"),step.get("site")
        off,on = step.get("off"),step.get("on")
        if (type(action) is not int or not 0<=action<len(tables)
                or not _rows(off,n) or not _rows(on,n) or not (on or off) or (len(tables[action])==1 and on)):
            return fail
        if ranks is not None:
            begin,end = ranks[i],ranks[i]+1
        else:
            if (not _valid_site(site,path,limit) or site["byteOffset"]["start"] in sites
                    or any(k in step for k in ("frame","localOn","localOff"))):
                return fail
            begin,end = site["byteOffset"]["start"],site["byteOffset"]["end"]
            sites.add(begin)
        for index,group in enumerate((off,on)):
            for k in group:
                if k not in states or positions[k]>begin:
                    return fail
                positions[k] = end
                states[k] = tables[action][index][states[k]]
    bad = [row for row,state in states.items() if state not in allowed]
    if f["violations"]!=bad or f.get("comparison")!=("present" if bad else "absent"):
        return fail
    return None,(policy,tables,allowed,start)



def _verify_either(f,side,path):
    from .event_requirement import _ROLE
    from .review_observations import _point
    fail = "unverified",None
    if not _point(side,path) or side.get("matchByteOffset")!=side["byteOffset"]:
        return fail
    if f.get("comparison")!="support":
        if "action" in f or _ROLE in f["assumptions"]:
            return fail
        return _replay(f,side,path)
    site,key,index,arity = f.get("site"),f.get("policy"),f.get("action"),f.get("arity")
    if (not _site(site) or site["file"]!=path or site["byteOffset"]!=side["byteOffset"]
            or site["line"]!=side["line"] or f["assumptions"]!=[_ROLE]
            or type(key) is not str or len(key)!=64 or not re.fullmatch("[a-f0-9]+",key)
            or type(index) is not int or not 0<=index<16 or type(arity) is not int or arity not in (0,1)
            or any(k in f for k in ("violations","events","transitions","reached"))):
        return fail
    return None,("support",key,index,arity)


def _anchor(item,direction,site,action,arity):
    side = item[direction]
    pos = site["byteOffset"]
    return (direction,item["file"],item["ruleId"],side["language"],
            side["facts"]["event_requirement"]["policy"],site["line"],pos["start"],pos["end"],action,arity)


def select_markers(report):
    """Join only matching roles proven by reached actions in the same review.

    First verify all receipts, including positive observations. A positive
    observation can corroborate an action but must itself stay in the queue.
    """
    from .review_questions import select_question
    unverified,counts = select_question(report,"event_requirement","event-observations",_verify_either)
    kept = {id(row) for row in unverified}
    anchors = set()
    waiting = []
    by_reason = counts["retainedByReason"]

    def retain(row,why):
        kept.add(id(row))
        by_reason[why] = by_reason.get(why,0)+1

    for item in report["items"]:
        if not item.get("needsReview") or id(item) in kept:
            continue
        if type(item.get("ruleId")) is not str or not item["ruleId"]:
            retain(item,"unverified")
            continue
        sides = ("after",) if item["status"]=="added" else ("before","after")
        proposed = []
        match = False
        for direction in sides:
            f = item[direction]["facts"]["event_requirement"]
            if f["comparison"]=="support":
                proposed.append(_anchor(item,direction,f["site"],f["action"],f["arity"]))
                continue
            match |= f["comparison"]=="present"
            for step in f["events"]:
                action = step["action"]
                if len(anchors)<8192:
                    anchors.add(_anchor(item,direction,step["site"],action,len(f["transitions"][action])-1))
        if proposed:
            waiting.append((item,proposed))
        elif match:
            retain(item,"match")

    supporting = 0
    for item,proposed in waiting:
        if all(key in anchors for key in proposed):
            supporting += 1
        else:
            retain(item,"unconfirmed-action")
    selected = [item for item in report["items"] if id(item) in kept]
    deferred = counts["pending"]-len(selected)
    counts.update(selected=len(selected),deferred=deferred,supporting=supporting,answered=deferred-supporting)
    return selected,counts
