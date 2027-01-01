"""Dependent drawing frames. Versions belong to roots, not to variable slots."""
from .decision_errors import Unsupported

COHORTS = {"live-views": ("refresh","withdraw"), "prior-views": ("refresh","withdraw","mark")}
EXTRA = {**COHORTS, "owner-ended": (), "expired-view": ("refresh",),
         "release-view": (), "release-borrowed": ("otherAcquire",),
         "release-invalid": ("otherAcquire",), "release-marked": ("clear",)}
NOTE = ("each derived identity is a proper view of exactly one drawing, "
        "copies preserve identity, refresh expires earlier views of that root only")


def bind(obj):
    from .call_contexts import _IDENTIFIER
    from .contracts import _require, _shape
    check = obj.get("check")
    _require(type(check) is str and check in EXTRA, "expected an explicit view observation")
    markers = ("acquire", "release", "use", "derive", *EXTRA[check])
    optional = tuple(k for k in ("branches","classify") if k in obj)
    _shape(obj, "model", "check", *markers, *optional)
    if "classify" in obj:
        _require(type(obj["classify"]) is str and obj["classify"]=="markers",
                 "expected an explicit marker classification")
    if "branches" in obj:
        _require(type(obj["branches"]) is str and obj["branches"]=="zero-tests",
                 "expected zero-tests on numeric formals")
    names = [obj[k] for k in markers]
    _require(all(type(x) is str and _IDENTIFIER.fullmatch(x) for x in names)
             and len(set(names)) == len(names), "expected distinct direct view markers")
    return dict(obj)


def _need(condition):
    if not condition:
        raise Unsupported("unverified drawing ownership, view lifetime or marker sequence")


def assess(check, events):
    """Replay a bounded prefix once, then project the selected ownership chain."""
    _need(type(check) is str and check in EXTRA and events)
    roles = ("acquire", "derive", "release", "use", "bind", "lost", *EXTRA[check])
    roots, parents, born, creation = [], [], [], []
    versions, refreshed, closed, dirty = {}, {}, {}, {}
    borrowed = set()
    withdrawn, marks = set(), {}
    for i,event in enumerate(events):
        idx, role = event["handle"], event["role"]
        _need(role in roles and ("parent" in event) == (role == "derive"))
        if i == len(events)-1:
            _need(role == ("release" if check.startswith("release-") else "use") and idx < len(roots))
            break
        if role in ("bind","lost"):
            continue
        if role in ("acquire","otherAcquire","derive"):
            _need(idx == len(roots) and len(roots)<32)
            if role == "derive":
                parent = event["parent"]
                _need(type(parent) is int and 0<=parent<idx)
                root = roots[parent]
                _need(parent not in withdrawn and root not in closed and (parent==root or born[parent]==versions[root]))
            else:
                parent, root = None, idx
                versions[root] = 0
                if role == "otherAcquire":
                    borrowed.add(root)
            parents.append(parent)
            roots.append(root)
            born.append(versions[root])
            creation.append(i)
            continue
        _need(idx < len(roots))
        root = roots[idx]
        _need(idx not in withdrawn and root not in closed and (root==idx or born[idx]==versions[root]))
        if role == "withdraw":
            _need(idx != root)
            withdrawn.add(idx)
        elif role == "mark":
            _need(idx == root)
            marks[root] = i
        elif role == "use":
            dirty[root] = i
        else:
            _need(root==idx)
            if role == "release":
                _need(root not in borrowed)
                closed[root] = i
            elif role == "refresh":
                versions[root] += 1
                refreshed[root] = i
            else:
                _need(role=="clear")
                dirty.pop(root,None)

    chain = [idx]
    while parents[chain[-1]] is not None:
        chain.append(parents[chain[-1]])
    root = chain[-1]
    expired = root != idx and born[idx] != versions[root]
    if check in COHORTS:
        _need(root == idx and root not in closed)
        # Lost bindings are not revocations. Withdrawals affect one identity
        # regardless of its aliases. A refresh advances just this owner's clock.
        live = [h for h,r in enumerate(roots) if r==root and h!=root
                and h not in withdrawn and born[h]==versions[root]]
        if check == "prior-views":
            _need(root in marks)
            pending = [h for h in live if creation[h] < marks[root]]
        else:
            pending = live.copy()
        witness = creation[pending[0]] if pending else None
    elif check == "owner-ended":
        witness = closed.get(root)
    elif check == "expired-view":
        _need(root not in closed)
        witness = refreshed[root] if expired else None
    elif check == "release-view":
        _need(root not in closed)
        witness = creation[idx] if root!=idx else None
    elif check == "release-borrowed":
        _need(root==idx and root not in closed)
        witness = creation[root] if root in borrowed else None
    elif check == "release-invalid":
        witness = closed.get(root)
        if witness is None and (root!=idx or root in borrowed):
            witness = creation[idx]
    else:
        _need(check=="release-marked" and root==idx and root not in closed)
        witness = dirty.get(root)
    fields = dict(check=check, selectedOwner=root, viewPath=chain[::-1],
                  borrowed=root in borrowed, ownerEnded=root in closed, expired=expired,
                  marked=root in dirty, ownerVersion=versions[root],
                  viewVersion=versions[root] if root==idx else born[idx])
    if check in COHORTS:
        fields.update(liveViews=live, pendingViews=pending)
        if check == "prior-views":
            fields["markEvent"] = marks[root]
    return witness is not None, fields, witness


def signature(fact):
    found, fields, witness = assess(fact.get("check"),fact["events"])
    _need(not found and witness is None and "witnessEvent" not in fact)
    for name,expected in fields.items():
        value = fact.get(name)
        _need(type(value) is type(expected) and value==expected)
        if name in ("viewPath","liveViews","pendingViews"):
            _need(all(type(x) is int for x in value))
    return "views", fields["check"]
