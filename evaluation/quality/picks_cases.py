"""Generate inert identity questions. Source strings remain data."""
import hashlib
import itertools
import json
import random

EXT = dict(java="java", javascript="js", typescript="ts", tsx="tsx",
           arkts="ets", python="py")
LABELS = ("must", "distinct", "may")


def _models():
    # Two stable roots and two branch locals. Each pair gives the root
    # observed when the flag is true and false, respectively.
    pools = {key: [] for key in LABELS}
    pairs = list(itertools.product(range(2), repeat=2))
    for x, y in itertools.permutations(pairs, 2):
        for width in (2, 3):
            for args in itertools.permutations(range(4), width):
                for slot, selected in enumerate(args):
                    if selected < 2:
                        continue
                    values = ((0, 0), (1, 1), x, y)
                    for other in range(4):
                        if other == selected:
                            continue
                        equal = [a == b for a, b in zip(values[selected], values[other])]
                        kind = "must" if all(equal) else "may" if any(equal) else "distinct"
                        pools[kind].append((x, y, args, slot, other))
    return pools


def _case(lang, index, model, truth, guard):
    x, y, args, slot, other = model
    py = lang == "python"
    java = lang == "java"
    typed = lang not in ("javascript", "python", "java")
    names = ("amber cedar east west", "lake hill top bottom",
             "stone leaf upper lower", "red blue nearSide farSide")[index % 4].split()
    params = ("first middle last", "alpha beta gamma",
              "one two three")[index % 3].split()[:len(args)]
    result = ("answer", "picked", "outcome")[index % 3]
    helper = ("choose", "project", "take", "pick")[index % 4]
    flag = ("toggle", "flip")[index % 2]
    actual = [names[i] for i in args]
    returned = params[slot]
    extra = []
    if guard == 0:
        extra = [("note", params[0])]
    if guard == 1:
        actual[slot] = ("[]" if py else "new Object()" if java else "{}")
    if guard == 2:
        extra = [("aliasValue", returned)]
        returned = "aliasValue"
    if guard == 3:
        actual[slot] = (f"{actual[0]} if {flag} else {actual[1]}" if py else
                        f"{flag} ? {actual[0]} : {actual[1]}")
    lines = ["class Sample {"] if java else []

    def emit(level, line):
        lines.append("    " * (level + int(java)) + line)

    def header(name, parameters, switch=False):
        if py:
            return f"def {name}({', '.join(parameters)}):"
        kind = "boolean" if switch else "Object" if java else "object"
        if java:
            prefix = "static Object " if switch else "private static Object "
            formal = ", ".join(kind + " " + p for p in parameters)
            return prefix + name + "(" + formal + ") {"
        formal = ", ".join(p + (": " + kind if typed else "") for p in parameters)
        return "function " + name + "(" + formal + ")" + (": object" if typed else "") + " {"

    def local(name, value=None):
        if py and value is None:
            return
        prefix = "" if py else "Object " if java else "let "
        annotation = ": object" if typed else ""
        init = "" if value is None else " = " + value
        emit(1, prefix + name + annotation + init + end)

    end = "" if py else ";"
    emit(0, header(helper, params))
    for name, value in extra:
        local(name, value)
    emit(1, "return " + returned + end)
    if not py:
        emit(0, "}")
    lines.append("")
    emit(0, header("inspectPair" + lang.title(), [flag], True))
    for name in names[:2]:
        local(name, "[]" if py else "new Object()" if java else "{}")
    for name in names[2:]:
        local(name)
    for path, start in enumerate((f"if {flag}:" if py else f"if ({flag}) {{",
                                  "else:" if py else "} else {")):
        emit(1, start)
        for name, pair in zip(names[2:], (x, y)):
            emit(2, name + " = " + names[pair[path]] + end)
    if not py:
        emit(1, "}")
    local(result, helper + "(" + ", ".join(actual) + ")")
    emit(1, "return " + result + end)
    if not py:
        emit(0, "}")
    if java:
        lines.append("}")
    source = "\n".join(lines) + "\n"
    offset = source.encode().rindex(result.encode())
    return dict(id=f"{lang}-{index:02d}", language=lang, file="Sample." + EXT[lang],
                source=source, start=offset, end=offset + len(result.encode()),
                left=result, right=names[other],
                group="regular" if guard is None else "protection", truth=truth)


def frozen():
    rows = []
    pools = _models()
    for seed, lang in enumerate(EXT):
        rng = random.Random(5400 + seed)
        choices = []
        seen = set()
        for label in LABELS:
            for width in (2, 3):
                pool = [m for m in pools[label] if len(m[2]) == width]
                rng.shuffle(pool)
                remaining = 6
                for m in pool:
                    if m[:4] in seen:
                        continue
                    seen.add(m[:4])
                    choices.append((m, label, None))
                    remaining -= 1
                    if not remaining:
                        break
        choices.extend((rng.choice(pools["may"]), None, i) for i in range(4))
        rng.shuffle(choices)
        rows.extend(_case(lang, i, *choice) for i, choice in enumerate(choices, 1))
    return rows


def _digest(data):
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def registration():
    rows = frozen()
    inputs = [{k: v for k, v in row.items() if k != "truth"} for row in rows]
    truths = [{k: row[k] for k in ("id", "truth")} for row in rows]
    return dict(count=len(rows), inputs_sha256=_digest(inputs), truth_sha256=_digest(truths))
