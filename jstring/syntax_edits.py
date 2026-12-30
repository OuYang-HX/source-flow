"""Optional single-edit reuse of a previously parsed UTF-8 snapshot."""
from tree_sitter import Parser, Tree


def _common(old: bytes, new: bytes, limit: int, *, suffix: bool) -> int:
    # Compare bounded chunks in C. Halve a mismatching chunk until we
    # locate its first differing byte (from the selected end).
    matched = 0
    size = 32768
    while matched < limit:
        size = min(size, limit - matched)
        a = len(old) - matched - size if suffix else matched
        b = len(new) - matched - size if suffix else matched
        if old.startswith(new[b:b + size], a):
            matched += size
        elif size == 1:
            break
        else:
            size //= 2

    # Matching bytes may end partway through a code point. For a suffix,
    # a leading continuation byte is shared by both inputs. For a prefix,
    # valid UTF-8 implies identical continuation status after matching bytes.
    while matched:
        edge = len(old) - matched if suffix else matched
        if edge == len(old) or old[edge] & 0xC0 != 0x80:
            break
        matched -= 1
    return matched


def _point(data: bytes, end: int, start: int = 0, row: int = 0) -> tuple[int, int]:
    # Tree-sitter counts LF and byte columns, including CR before an LF.
    return row + data.count(b"\n", start, end), end - data.rfind(b"\n", 0, end) - 1


def reparse(parser: Parser, tree: Tree, old: bytes, new: bytes) -> Tree | None:
    """Use normalized, valid UTF-8 for the same grammar. None requests a full parse."""
    shorter, longer = sorted((len(old), len(new)))
    if shorter < 1024 or longer > 4 * 1024 * 1024 or tree.root_node.has_error:
        return None
    budget = longer // 4
    if longer - shorter > budget:
        return None
    start = _common(old, new, shorter, suffix=False)
    if start == longer:
        return None
    tail = _common(old, new, shorter - start, suffix=True)
    if longer - start - tail > budget:
        return None

    old_end, new_end = len(old) - tail, len(new) - tail
    origin = _point(old, start)
    edited = tree.copy()
    edited.edit(start, old_end, new_end, origin,
                _point(old, old_end, start, origin[0]),
                _point(new, new_end, start, origin[0]))
    return parser.parse(new, edited)
