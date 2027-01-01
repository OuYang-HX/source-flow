"""Hand-labelled Java drawing lessons. No Java fragment is executed.

The last assigned item is the first visit with a break, otherwise the last
visit. Lists retain duplicates. LinkedHashSet retains first insertion order.
For HashSet consider every encounter order of the distinct objects.
"""

from typing import NamedTuple


class _Card(NamedTuple):
    family: str
    expected: str
    container: str
    additions: str
    right: str
    stop: bool
    alias: bool = False
    copy: str = ""
    before: str = ""
    during: str = ""
    ink: str = ""


_HASH = "public int hashCode() { return 3; }"
_EQUAL = "public boolean equals(Object other) { return other instanceof Ink; } " + _HASH


_CALIBRATION = (
    _Card("front", "must", "ArrayList", "a b", "a", True),
    _Card("first-insertion", "must", "LinkedHashSet", "a b a", "b", False),
    _Card("one-swatch", "must", "HashSet", "a a", "a", True),
    _Card("last", "distinct", "LinkedList", "a b", "a", False),
    _Card("leading-blue", "distinct", "LinkedHashSet", "b a", "a", True),
    _Card("unused-color", "distinct", "HashSet", "a b", "c", False),
    _Card("unordered-first", "may", "HashSet", "a b", "a", True),
    _Card("unordered-last", "may", "HashSet", "a b c", "b", False),
    _Card("custom-hash", "unknown", "HashSet", "a b", "b", True, ink=_HASH),
    _Card("grow-list", "unknown", "ArrayList", "a b", "a", True, during="set.add(c);"),
    _Card("erase-tone", "unknown", "LinkedHashSet", "a b", "b", False, before="set.remove(a);"),
    _Card("reverse-list", "unknown", "ArrayList", "a b", "a", True, before="java.util.Collections.reverse(set);"),
    _Card("read-back", "must", "LinkedList", "a b", "a", True, before="right = set.get(0);"),
)

_HELDOUT = (
    _Card("copied-end", "must", "LinkedList", "a b tint", "c", False, copy="c"),
    _Card("repeated-end", "must", "ArrayList", "a b a", "a", False, alias=True),
    _Card("one-identity", "must", "HashSet", "tint b tint", "b", False, copy="b"),
    _Card("repeated-middle", "distinct", "LinkedHashSet", "a b c a b", "b", False, alias=True),
    _Card("copied-front", "distinct", "ArrayList", "tint b a", "a", True, copy="b"),
    _Card("absent-color", "distinct", "HashSet", "tint c b", "a", True, copy="b"),
    _Card("unordered-copy", "may", "HashSet", "c tint a c", "tint", True, copy="b"),
    _Card("unordered-alias", "may", "HashSet", "b a b", "a", False, alias=True),
    _Card("custom-equality", "unknown", "LinkedHashSet", "b c b", "c", False, ink=_EQUAL),
    _Card("grow-alias", "unknown", "HashSet", "a b", "b", True, alias=True,
          during="set.add(c);"),
    _Card("erase-copy", "unknown", "ArrayList", "a tint c", "a", True, copy="b",
          before="set.remove(tint);"),
    _Card("mapped", "unknown", "LinkedList", "a b", "b", False, before="set.replaceAll(v -> c);"),
    _Card("replace-color", "distinct", "LinkedList", "b a", "b", False,
          before="set.set(1, c);"),
)


def _source(card):
    kind = card.container
    ink = "class Ink { " + card.ink + " }" if card.ink else "class Ink {}"
    lines = [f"import java.util.{kind};", ink, "class Pad {", "    static void draw() {"]
    body = ["Ink a = new Ink();", "Ink b = new Ink();", "Ink c = new Ink();",
            f"{kind}<Ink> set = new {kind}<Ink>();"]
    if card.copy:
        body.append(f"Ink tint = {card.copy};")
    if card.alias:
        body.append(f"{kind}<Ink> tray = set;")
    body.extend(f"set.add({value});" for value in card.additions.split())
    body.extend(("Ink left = c;", f"Ink right = {card.right};"))
    if card.before:
        body.append(card.before)
    container = "tray" if card.alias else "set"
    body.extend((f"for (Ink item : {container}) {{", "    left = item;"))
    if card.during:
        body.append("    " + card.during)
    if card.stop:
        body.append("    break;")
    body.extend(("}", "boolean mark = true;"))
    lines.extend("        " + row for row in body)
    lines.extend(("    }", "}"))
    return "\n".join(lines) + "\n"


def cases() -> list[dict]:
    return [
        dict(id=f"encounter-{split}-{card.family}", split=split, source=_source(card),
             expected=card.expected)
        for split, cards in (("calibration", _CALIBRATION), ("heldout", _HELDOUT))
        for card in cards
    ]
