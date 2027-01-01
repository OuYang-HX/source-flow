"""Independent, fixed input-choice labels. Never derive labels from analyzer output."""

from textwrap import indent


# language, suffix, local vocabulary, base value
_DIALECTS = (
    ("java", "java", "fern", 11),
    ("javascript", "js", "reed", 21),
    ("typescript", "ts", "cove", 31),
    ("tsx", "tsx", "pine", 41),
    ("arkts", "ets", "lake", 51),
    ("python", "py", "moss", 61),
    ("go", "go", "dune", 71),
    ("c", "c", "clay", 81),
    ("cpp", "cpp", "ash", 91),
    ("rust", "rs", "elm", 101),
)

# The single caller fixes the input. A second distinct caller introduces a choice.
_CALIBRATION = (
    ("alias", "regular", "defer"),
    ("single_caller", "regular", "defer"),
    ("distinct_callers", "regular", "keep"),
    ("unknown_result", "protection", "keep"),
)

# The sum is closed only when both operands are fixed. The branch has two
# different literal definitions. No assumptions about array contents are safe.
_HELDOUT = (
    ("fixed_sum", "regular", "defer"),
    ("open_sum", "regular", "keep"),
    ("branch", "regular", "keep"),
    ("dynamic_index", "protection", "keep"),
)


# Append the new blocks after the first 80 rows. A direct caller does not
# close an input when it passes an open parameter or an unresolved result.
_MORE_CALIBRATION = (
    ("literal", "regular", "defer"),
    ("open_parameter", "regular", "keep"),
    ("open_caller", "regular", "keep"),
    ("unknown_caller_input", "protection", "keep"),
)

# Follow the relay back to its origin. The helper bodies have a single
# return, but only the literal return has a known value.
_MORE_HELDOUT = (
    ("fixed_helper", "regular", "defer"),
    ("fixed_relay", "regular", "defer"),
    ("open_relay", "regular", "keep"),
    ("unknown_helper", "protection", "keep"),
)


def _function(lang, name, params, body):
    """params contains (name, role) pairs. Body lines already have inner indentation."""
    if lang in ("python", "javascript"):
        args = ", ".join(key for key, _ in params)
    elif lang in ("c", "cpp"):
        args = ", ".join(
            f"int {key}[]" if role == "array" else f"int {key}" for key, role in params
        ) or "void"
    else:
        scalar, array, index, separator = {
            "java": ("int", "int[]", "int", " "),
            "go": ("int", "[]int", "int", " "),
            "rust": ("i32", "[i32; 2]", "usize", ": "),
        }.get(lang, ("number", "number[]", "number", ": "))
        types = {"scalar": scalar, "array": array, "index": index}
        args = ", ".join(
            f"{types[role]} {key}" if lang == "java" else f"{key}{separator}{types[role]}"
            for key, role in params
        )
    signature = f"{name}({args})"
    block = indent("\n".join(body), "    ")
    if lang == "python":
        return f"def {signature}:\n{block}"
    header = {
        "java": f"static int {signature}",
        "javascript": f"function {signature}",
        "go": f"func {signature} int",
        "rust": f"fn {signature} -> i32",
        "c": f"int {signature}",
        "cpp": f"int {signature}",
    }.get(lang, f"function {signature}: number")
    return f"{header} {{\n{block}\n}}"


def _render(lang, stem, base, family):
    end = "" if lang in ("go", "python") else ";"
    sink, entry = stem + "Draw", stem + "Frame"
    value, local = stem + "Value", stem + "Level"
    first, second = str(base), str(base + 3)
    funcs = [_function(lang, sink, [(value, "scalar")], [f"return {value}{end}"])]
    params, body, callers = [], [], []
    if family in ("alias", "branch"):
        prefix = {
            "python": "", "go": "", "rust": "let mut " if family == "branch" else "let ",
            "java": "int ", "c": "int ", "cpp": "int ",
        }.get(lang, "let ")
        assign = ":=" if lang == "go" else "="
        body.append(f"{prefix}{local} {assign} {first}{end}")
        if family == "branch":
            params.append((value, "scalar"))
            test = f"{value} > 0"
            update = f"    {local} = {second}{end}"
            if lang == "python":
                body.extend([f"if {test}:", update])
            else:
                condition = test if lang in ("go", "rust") else f"({test})"
                body.extend([f"if {condition} {{", update, "}"])
        arg = local
    elif family in ("single_caller", "distinct_callers"):
        params.append((value, "scalar"))
        arg = value
        callers.append((stem + "Start", first))
        if family == "distinct_callers":
            callers.append((stem + "Resume", second))
    elif family in ("fixed_sum", "open_sum"):
        if family == "open_sum":
            params.append((value, "scalar"))
        arg = f"{value if params else first} + {second}"
    elif family == "unknown_result":
        arg = f"{stem}Read()"
    elif family == "dynamic_index":
        items, index = stem + "Items", stem + "Index"
        params.extend([(items, "array"), (index, "index")])
        arg = f"{items}[{index}]"
    elif family == "literal":
        arg = first
    elif family in ("open_parameter", "open_caller", "unknown_caller_input"):
        params.append((value, "scalar"))
        arg = value
        if family == "unknown_caller_input":
            callers.append((stem + "Start", f"{stem}Read()"))
    elif family in ("fixed_helper", "unknown_helper"):
        helper = stem + "Seed"
        returned = second if family == "fixed_helper" else f"{stem}Read()"
        funcs.append(_function(lang, helper, [], [f"return {returned}{end}"]))
        arg = f"{helper}()"
    elif family in ("fixed_relay", "open_relay"):
        params.append((value, "scalar"))
        arg = f"{value} * 2"
    else:
        raise ValueError(family)

    # Delimit the argument at construction time. The signature can contain
    # exactly the same spelling as the call, especially in Python and JS.
    body.append(f"return {sink}(@{arg}@){end}")
    funcs.append(_function(lang, entry, params, body))
    for name, literal in callers:
        funcs.append(_function(lang, name, [], [f"return {entry}({literal}){end}"]))
    if family in ("open_caller", "fixed_relay", "open_relay"):
        upstream, relay = stem + "Input", stem + "Pass"
        funcs.append(_function(lang, relay, [(upstream, "scalar")], [
            f"return {entry}({upstream}){end}"
        ]))
        if family != "open_caller":
            seed = stem + "Origin"
            outer = [(seed, "scalar")] if family == "open_relay" else []
            funcs.append(_function(lang, stem + "Start", outer, [
                f"return {relay}({seed if outer else first}){end}"
            ]))
    program = "\n\n".join(funcs) + "\n"
    if lang == "java":
        program = "class " + stem.title() + " {\n" + indent(program, "    ") + "}\n"
    elif lang == "go":
        program = f"package {stem}\n\n" + program
    before, argument, after = program.split("@")
    start = len(before.encode("utf-8"))
    return before + argument + after, start, start + len(argument.encode("utf-8"))


def _block(calibration, heldout):
    result = []
    for lang, suffix, stem, base in _DIALECTS:
        for split, plan in (("calibration", calibration), ("heldout", heldout)):
            for family, group, expected in plan:
                key = f"{lang}_{family}"
                source, start, end = _render(lang, stem, base, family)
                result.append(dict(
                    id=key, file=f"{key}.{suffix}", language=lang, source=source,
                    start=start, end=end, split=split, group=group, family=family,
                    expected=expected,
                ))
    return result


def cases() -> list[dict]:
    return _block(_CALIBRATION, _HELDOUT) + _block(_MORE_CALIBRATION, _MORE_HELDOUT)
