"""Native renderings of the same stage cards, retaining their original splits."""

from .helper_local_cases import _EXTENSIONS, _header
from .stage_slots_cases import _CALIBRATION, _DISPLAYS, _HELDOUT


def _render(lang, storage, model, sketch):
    display, params, mask = _DISPLAYS[model]
    rust = lang == "rust"
    fields = storage == "fields"
    first, second = sketch.initial
    lines = ["// 绘画课 · 舞台动作"]
    if fields:
        slots = ("a.red", "a.blue")
        if rust:
            lines.append("struct Paint { red: i32, blue: i32 }")
            declaration = f"let mut a = Paint {{ red: {first}, blue: {second} }};"
        else:
            lines.append("struct Paint { int red; int blue; };")
            kind = "struct Paint" if lang == "c" else "Paint"
            declaration = f"{kind} a = {{{first}, {second}}};"
    else:
        slots = ("a[0]", "a[1]")
        if rust:
            declaration = f"let mut a: [i32; 2] = [{first}, {second}];"
        else:
            declaration = f"int a[2] = {{{first}, {second}}};"

    local = "static " if lang == "cpp" else ""
    lines.extend([local + _header(lang, display, params, False), "}", "",
                  _header(lang, "sketch", "x y z", False), "    " + declaration])
    test = sketch.condition + " > 0"
    lines.append(f"    if {test} {{" if rust else f"    if ({test}) {{")
    for alternate, branch in enumerate((sketch.yes, sketch.no)):
        if not branch:
            continue
        if alternate:
            lines.append("    } else {")
        for i, expression in enumerate(branch):
            target = slots[i]
            if sketch.guard in ("x", "y", "z"):
                if fields:
                    expression = f"chooseInk({sketch.guard}, {expression}, {target})"
                else:
                    index = sketch.guard + (" as usize" if rust else "")
                    target = f"a[{index}]"
            lines.append(f"        {target} = {expression};")
    lines.append("    }")
    if sketch.guard == "lend":
        # The returned value matters even for arrays or structs passed by value.
        lines.append(f"    {slots[0]} = lend({slots[0]}, {slots[1]});")
    args = ", ".join(slots[:mask.bit_count()])
    call = f"{display}({args})"
    lines.extend([f"    {call};", "}"])
    source = "\n".join(lines) + "\n"
    start = source.encode().rindex(call.encode())
    return source, start, start + len(call.encode())


def cases() -> list[dict]:
    rows = []
    for lang in ("c", "cpp", "rust"):
        for storage in ("indexed", "fields"):
            for split, models in (("calibration", _CALIBRATION), ("heldout", _HELDOUT)):
                for model, sketches in models.items():
                    for sketch in sketches:
                        source, start, end = _render(lang, storage, model, sketch)
                        table = None
                        if sketch.observations is not None:
                            table = [list(map(int, word)) for word in sketch.observations.split()]
                        rows.append({
                            "id": f"{storage}-{lang}-{split}-{model}-{sketch.family}",
                            "language": lang, "file": f"Sketch.{_EXTENSIONS[lang]}", "source": source,
                            "model": model, "storage": storage, "split": split,
                            "family": sketch.family, "entry": "sketch", "inputMask": 1,
                            "outputMask": _DISPLAYS[model][2], "start": start, "end": end,
                            "group": "protection" if sketch.expected == "unknown" else "regular",
                            "expected": sketch.expected, "table": table,
                            "dependencies": None if sketch.deps is None else list(sketch.deps),
                        })
    return rows
