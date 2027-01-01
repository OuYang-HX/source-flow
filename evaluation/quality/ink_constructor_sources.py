"""Render ink cards using pure value constructors and freely copied Items."""

import json


def _name(name):
    if not isinstance(name, str) or not name.isidentifier():
        raise ValueError("invalid binding")
    return "v_" + name


def _literal(value, rust):
    if value is None:
        return "blank()"
    if type(value) is bool:
        bit = json.dumps(value) if rust else str(int(value))
        return f"flag({bit})"
    if type(value) is int:
        return f"whole({value})"
    if type(value) is str:
        return f"text({json.dumps(value, ensure_ascii=False)})"
    if type(value) is tuple:
        if value == ("opaque",):
            return "unknown_part" if rust else "unknownPart"
        if len(value) == 2 and value[0] == "ref":
            return _name(value[1])
        raise ValueError("invalid ink reference")
    if type(value) is dict:
        constructor = "record"
        entries = []
        for key, item in value.items():
            pair = f"{json.dumps(key, ensure_ascii=False)}, {_literal(item, rust)}"
            entries.append(f"({pair})" if rust else pair)
    elif type(value) is list:
        constructor = "series"
        entries = [_literal(item, rust) for item in value]
    else:
        raise ValueError("invalid ink value")
    if rust:
        return f"{constructor}([{', '.join(entries)}])"
    return f"{constructor}({', '.join([str(len(entries)), *entries])})"


def render(ext, bindings, expr):
    if ext not in ("c", "cpp", "rs"):
        raise ValueError("unsupported ink language")
    rust = ext == "rs"
    header = "fn paint(unknown_part: Item)" if rust else "void paint(Item unknownPart)"
    kind = "let" if rust else "Item"
    prefix = header + " {\n" + "".join(
        f"    {kind} {_name(name)} = {_literal(value, rust)};\n" for name, value in bindings
    ) + "    "
    call = f"draw({_literal(expr, rust)})"
    start = len(prefix.encode("utf-8"))
    return prefix + call + ";\n}\n", start, start + len(call.encode("utf-8"))
