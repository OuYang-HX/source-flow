"""Render the ink decks and locate the whole draw call in UTF-8 bytes."""

import json


def render(ext, bindings, expr):
    prefix, indent, suffix = {
        "java": ("class Page {\n    void paint(Object unknownPart) {\n", "        ", ";\n    }\n}\n"),
        "go": ("package page\n\nfunc paint(unknownPart any) {\n", "    ", "\n}\n"),
        "sql": ("SELECT ", "", ";\n"),
    }[ext]
    names = {}
    lines = []
    serial = 0

    def term(value):
        nonlocal serial
        if isinstance(value, tuple):
            if value == ("opaque",):
                return "unknownPart"
            if len(value) == 2 and value[0] == "ref":
                return names[value[1]]
            raise ValueError("invalid ink term")

        if isinstance(value, (dict, list)):
            mapping = isinstance(value, dict)
            if ext == "java":
                name = f"t{serial}"
                serial += 1
                kind = "LinkedHashMap<String,Object>" if mapping else "ArrayList<Object>"
                lines.append(f"var {name} = new java.util.{kind}();")
                if mapping:
                    for key, child in value.items():
                        lines.append(f"{name}.put({term(key)}, {term(child)});")
                else:
                    for child in value:
                        lines.append(f"{name}.add({term(child)});")
                return name

            if mapping:
                separator = ": " if ext == "go" else ", "
                parts = [term(k) + separator + term(v) for k, v in value.items()]
            else:
                parts = [term(child) for child in value]
            body = ", ".join(parts)
            if ext == "go":
                return ("map[string]any" if mapping else "[]any") + "{" + body + "}"
            return ("json_object" if mapping else "json_array") + "(" + body + ")"

        if value is None:
            return {"java": "null", "go": "nil", "sql": "NULL"}[ext]
        if ext == "sql":
            if isinstance(value, str):
                return "'" + value.replace("'", "''") + "'"
            if isinstance(value, bool):
                return "json('true')" if value else "json('false')"
        return json.dumps(value, ensure_ascii=False, allow_nan=False)

    for name, value in bindings:
        rhs = term(value)
        if ext == "sql":
            names[name] = rhs
        else:
            names[name] = "v_" + name
            if ext == "java":
                lines.append(f"Object {names[name]} = {rhs};")
            else:
                lines.append(f"var {names[name]} any = {rhs}")

    call = "draw(" + term(expr) + ")"
    prefix += "".join(indent + line + "\n" for line in lines) + indent
    start = len(prefix.encode())
    return prefix + call + suffix, start, start + len(call.encode())
