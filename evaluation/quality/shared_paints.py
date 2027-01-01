"""Inert palette exercises with handwritten labels for shared mutable arrays."""

from typing import NamedTuple

from .helper_local_cases import _EXTENSIONS


class _Card(NamedTuple):
    family: str
    expected: str
    relation: str | None
    steps: tuple[str, ...]


# A bracketed initializer always allocates a new array. In the second lesson,
# row names refer to one-dimensional arrays, palette and view to two-dimensional ones.
_CALIBRATION = (
    _Card("direct", "present", "same", ("view = palette",)),
    _Card("through-tray", "present", "same", ("tray = palette", "view = tray")),
    _Card("fresh-paint", "absent", "separate", ("palette[0] = 3", "view = [3, 5]")),
    _Card("new-palette", "absent", "separate", ("view = palette", "palette = [3, 5]")),
    _Card("borrowed-view", "unknown", None, ("view = borrow(palette)",)),
    _Card("borrowed-palette", "unknown", None, ("view = palette", "palette = tint(view)")),
)

_HELDOUT = (
    _Card("saved-row", "present", "nested",
          ("strip = palette[1]", "view = [strip, spare]")),
    _Card("inserted-row", "present", "nested",
          ("view = [spare, extra]", "view[1] = palette[0]")),
    _Card("separate-rows", "absent", "separate",
          ("palette[0] = first", "view = [spare, extra]")),
    _Card("replaced-row", "absent", "separate",
          ("view = [palette[1], spare]", "view[0] = extra")),
    _Card("uncertain-row", "unknown", None,
          ("view = [palette[1], spare]", "view[slot] = extra")),
    _Card("borrowed-row", "unknown", None,
          ("strip = borrow(palette[0])", "view = [strip, spare]")),
)


def _render(lang, model, split, card):
    py, go, java = lang == "python", lang == "go", lang == "java"
    typed = lang in ("typescript", "tsx", "arkts")
    deep = split == "heldout"
    returning = model == "return"
    dynamic = card.family == "uncertain-row"
    prefix = "    " if java else ""
    suffix = "" if py or go else ";"
    lines = [("#" if py else "//") + f" 绘画课 · {lang}"]
    if java:
        lines.append("class Scene {")
    if go:
        lines.append("package scene")

    def shape(rank):
        if go:
            return "[]" * rank + "int"
        return ("int" if java else "number") + "[]" * rank

    def begin(name, params, result):
        if java:
            head = f"static {result or 'void'} {name}({params}) {{"
        elif go:
            head = f"func {name}({params})" + (f" {result}" if result else "") + " {"
        elif py:
            head = f"def {name}({params}):"
        else:
            head = f"function {name}({params})" + (f": {result or 'void'}" if typed else "") + " {"
        lines.append(prefix + head)

    def param(name, rank):
        if java:
            return shape(rank) + " " + name
        if go:
            return name + " " + shape(rank)
        return name + ": " + shape(rank) if typed else name

    rank = 2 if deep else 1
    if not returning:
        begin("show", param("paints", rank), "")
        lines.append("    pass" if py else prefix + "}")
        lines.append("")
    begin("sketch", param("slot", 0) if dynamic else "", shape(rank) if returning else "")
    bound = set()

    def assign(step):
        target, value = step.split(" = ")
        depth = rank if target in ("palette", "view", "tray") else 1
        if value.startswith("[") and (java or go):
            value = ("new " if java else "") + shape(depth) + "{" + value[1:-1] + "}"
        op = " = "
        if "[" not in target and target not in bound:
            bound.add(target)
            if java:
                target = shape(depth) + " " + target
            elif go:
                op = " := "
            elif not py:
                target = "let " + target + (": " + shape(depth) if typed else "")
        lines.append(prefix + "    " + target + op + value + suffix)

    if deep:
        assign("first = [3, 5]")
        assign("second = [7, 9]")
        assign("palette = [first, second]")
        assign("spare = [3, 5]")
        if any("extra" in step for step in card.steps):
            assign("extra = [7, 9]")
    else:
        assign("palette = [3, 5]")
    for step in card.steps:
        assign(step)
    selected = "return view" + suffix if returning else "show(view)"
    lines.append(prefix + "    " + selected + ("" if returning else suffix))
    if not py:
        lines.append(prefix + "}")
    if java:
        lines.append("}")
    source = "\n".join(lines) + "\n"
    data = source.encode()
    start = data.rindex(selected.encode())
    origin = data.index(b"palette")
    return source, start, start + len(selected.encode()), origin, origin + len(b"palette")


def cases() -> list[dict]:
    rows = []
    for lang in ("java", "python", "go", "javascript", "typescript", "tsx", "arkts"):
        for model in ("argument", "return"):
            for split, cards in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
                for card in cards:
                    source, start, end, origin, stop = _render(lang, model, split, card)
                    rows.append({
                        "id": f"paints-{lang}-{model}-{split}-{card.family}",
                        "group": "protection" if card.relation is None else "regular",
                        "family": card.family, "model": model, "split": split,
                        "file": f"Scene.{_EXTENSIONS[lang]}", "language": lang,
                        "source": source, "start": start, "end": end,
                        "expected": card.expected, "relation": card.relation,
                        "originStart": origin, "originEnd": stop,
                    })
    return rows
