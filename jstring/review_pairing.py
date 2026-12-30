"""Optional pairing of edited selections with unchanged surrounding source.

Only revisit unpaired records. The previous matcher retains priority and a
new pair is always pending. Compare the exterior bytes in order per file,
so nested selections cannot multiply the file traversal cost.
"""
from collections import Counter, defaultdict

_MAX_BYTES = 8 * 1024 * 1024
_MAX_FILES = 256
_MAX_LOOKUPS = 2048
_MAX_WRAPPERS = 24
_MAX_CHILDREN = 256


def _key(site, size):
    # Both the whole match and the selected capture must have the same
    # unchanged prefix and suffix lengths, including any delimiters.
    lo, hi = site.span
    a, b = site.match
    return site.key(), lo, size-hi, a, size-b


def _slot(ev, site):
    if not site.line or site.digest is None:
        return None
    node = ev.exact_node(site.file, *site.span)
    if node is None or not node.is_named or node.is_extra or node.has_error:
        return None
    for _ in range(_MAX_WRAPPERS):
        parent = node.parent
        if not parent or parent.has_error:
            return None
        if parent.byte_range != site.span:
            if parent.child_count > _MAX_CHILDREN:
                return None
            if not any(child != node and not child.is_extra for child in parent.children):
                return None
            for i, child in enumerate(parent.children):
                if child == node:
                    return parent.type, i, parent.field_name_for_child(i)
            return None
        node = parent
    return None


def _equal_ends(a, b, widths, *, suffix):
    """Walk distinct lengths from the near end only until a mismatch."""
    ok = set()
    last = 0
    for width in sorted(set(widths)):
        if suffix:
            same = a[len(a)-width:len(a)-last] == b[len(b)-width:len(b)-last]
        else:
            same = a[last:width] == b[last:width]
        if not same:
            break
        ok.add(width)
        last = width
    return ok


def supplement(pairs, before, after, base, head):
    """Return a list retaining new order, then remaining old order, and counts."""
    pairs = list(pairs)
    info = dict(paired=0, limited=False)
    if not any(method == "unpaired" for _, _, method in pairs):
        return pairs, info
    # Include already mapped records in the uniqueness proof.
    old, new = Counter(), Counter()
    available = {}
    for a, b, method in pairs:
        if a is not None:
            key = _key(a, len(before[a.file]))
            old[key] += 1
            if method == "unpaired":
                available[key] = a
        if b is not None:
            new[_key(b, len(after[b.file]))] += 1
    pending = defaultdict(list)
    for i, (_, b, method) in enumerate(pairs):
        if method != "unpaired" or b is None:
            continue
        key = _key(b, len(after[b.file]))
        a = available.get(key)
        if a is None or old[key] != 1 or new[key] != 1:
            continue
        if a.names != b.names or not b.language or a.language != b.language:
            continue
        pending[b.file].append((key[1], key[2], i, a, b))
    used = set()
    budget, lookups = _MAX_BYTES, _MAX_LOOKUPS
    for n, (file, candidates) in enumerate(sorted(pending.items())):
        if n >= _MAX_FILES or lookups < 2:
            info["limited"] = True
            break
        left, right = before[file], after[file]
        size = len(left) + len(right)
        if size > budget:
            info["limited"] = True
            continue
        budget -= size
        if left == right:
            continue
        prefixes = _equal_ends(left, right, (e[0] for e in candidates), suffix=False)
        suffixes = _equal_ends(left, right, (e[1] for e in candidates), suffix=True)
        for start, end, i, a, b in candidates:
            if start not in prefixes or end not in suffixes or start + end == 0:
                continue
            if lookups < 2:
                info["limited"] = True
                break
            lookups -= 2
            old_slot = _slot(base, a)
            if old_slot is not None and old_slot == _slot(head, b):
                pairs[i] = a, b, "context"
                used.add(a)
    info["paired"] = len(used)
    return [entry for entry in pairs if entry[1] is not None or entry[0] not in used], info
