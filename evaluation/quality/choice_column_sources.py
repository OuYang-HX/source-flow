"""Lower drawing choices to a single-source PostgreSQL projection."""

import ast


def _expression(node, values):
    if isinstance(node, ast.Name):
        return values[node.id]
    if isinstance(node, ast.Constant) and type(node.value) is int and node.value >= 0:
        return str(node.value)
    if isinstance(node, ast.BinOp):
        op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*"}[type(node.op)]
        return f"({_expression(node.left, values)} {op} {_expression(node.right, values)})"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
        name = node.func.id
        args = [_expression(arg, values) for arg in node.args]
        if len(args) == 1:
            a, = args
            if name == "mirror":
                return f"({a})"
            if name == "cancel":
                return f"({a} - {a})"
            if name in ("fog", "cycle"):
                return f"{name}({a})"
        if len(args) == 2:
            a, b = args
            if name == "pool":
                return f"({a} + {b})"
            if name == "pick":
                return f"(CASE WHEN {a} = 0 THEN {b} ELSE {a} END)"
    raise ValueError("unsupported drawing expression")


def render(steps, role):
    if role not in ("setting", "resource"):
        raise ValueError("unknown projection role")
    values = dict(u="u", p="p", q="q", x="0", y="1")
    columns = ["u", "p", "q"]
    blocks = []
    source = "lesson AS src(u,p,q)"
    filters = []

    def condition(path):
        return " AND ".join(f"{value} {'=' if zero else '<>'} 0" for value, zero in path)

    def walk(items, path):
        nonlocal source
        for item in items:
            if item == "observe":
                if path:
                    filters.append(condition(path))
                return True
            if item == "return":
                filters.append("NOT (" + (condition(path) or "0 = 0") + ")")
                break
            if isinstance(item, tuple):
                guard, yes, no = item
                # Freeze the test before either arm can rebind its operand.
                test = values[guard[0]]
                zero = guard[1] == "0"
                if walk(yes, path + [(test, zero)]) or walk(no, path + [(test, not zero)]):
                    return True
                continue

            key, expr = item.split("=", 1)
            rhs = _expression(ast.parse(expr.strip(), mode="eval").body, values)
            # Writes in the other arm leave the previous coordinate intact.
            for test, zero in reversed(path):
                yes, no = (rhs, values[key]) if zero else (values[key], rhs)
                rhs = f"(CASE WHEN {test} = 0 THEN {yes} ELSE {no} END)"
            index = len(blocks) + 1
            alias = f"{key}{index}"
            block = f"layer{index}"
            blocks.append(f"{block} AS (SELECT {', '.join(columns)}, {rhs} AS {alias} FROM {source})")
            source = block
            values[key] = alias
            columns.append(alias)
        return False

    if not walk(steps, []):
        raise ValueError("missing drawing observation")
    prefix = "-- 画册坐标\n"
    query = "WITH " + ",\n".join(blocks) + "\n" if blocks else ""
    query += f"SELECT {values['x']} AS {role}_x, {values['y']} AS {role}_y FROM {source}"
    if filters:
        query += " WHERE " + " AND ".join(filters)
    start = len(prefix.encode())
    return prefix + query + ";\n", start, start + len(query.encode())
