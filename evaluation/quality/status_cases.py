"""Original Boolean drawing exercises. The paper ledger needs no parser or analyzer."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
import json

NAMES = {392: "declared-error-input-without-an-error-result",
         754: "declared-infrequent-input-and-dispatch-gate-disagree",
         705: "wrong-next-statement-after-declared-drawing-completion"}
LANG = {"java": "java", "py": "python", "cpp": "cpp", "c": "c", "go": "go", "rs": "rust",
        "js": "javascript", "ts": "typescript", "tsx": "tsx", "ets": "arkts"}
SELECTORS = {}
for ext in LANG:
    SELECTORS["unit-" + ext] = {"java": "method_declaration", "py": "function_definition",
                                "rs": "function_item", "c": "function_definition",
                                "cpp": "function_definition"}.get(ext, "function_declaration")
    SELECTORS["flag-" + ext] = "identifier"
    SELECTORS["mark-" + ext] = {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
    SELECTORS["leave-" + ext] = "return_expression" if ext == "rs" else "return_statement"
    SELECTORS["code-" + ext] = {"java": "decimal_integer_literal", "py": "integer", "go": "int_literal",
                                "rs": "integer_literal", "c": "number_literal", "cpp": "number_literal"}.get(ext, "number")

_FLAGS = ("ink", "page", "tone", "hue", "grid", "rim", "tip")
_CUBE = list(map(list, product((False, True), repeat=3)))


def require(test, reason):
    if not test:
        raise ValueError(reason)


def encoded(x):
    return (json.dumps(x, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()


def digest(x):
    return sha256(encoded(x)).hexdigest()


def _arm(test, *body):
    return test, body


def _plans():
    """Third column is the precomputed set of deviating input ordinals.

    Input ordinal = 4*ink + 2*page + tone. None is a guard. Integers in
    the body are returned literals. Other leaves are inert marker roles.
    """
    a = _arm
    success = (a("ink", 51), a("page", 56), 2)
    for tag, body, wrong in (
        ("one-channel", (a("ink", 51), 2), [2, 3]),
        ("prior-success", (a("ink", 2), a("page", 51), 2), [4, 5, 6, 7]),
        ("shortcut", (a("tone", 2), a("page", 51), a("ink", 56), 2), [3, 5, 7]),
        ("dead-report", (a("ink", 51), a("ink", 56), 2), [2, 3]),
        ("full", success, []),
        ("shared-signal", (a("page", 51), a("ink", 51), 2), []),
        ("swapped-details", (a("ink", 56), a("page", 51), 2), []),
        ("noisy", (*success[:-1], a("tone", 56), 2), []),
        ("other-channel", (a("ink", 51), 2), None),
        ("ambiguous-codes", success, None),
        ("short-register", success, None),
        ("budget", success, None),
    ):
        yield 392, tag, body, wrong

    nested = a("ink", a("!page", "gate"))
    for tag, body, wrong in (
        ("wrong-arm", (a("ink", a("page", "gate")), 64), [4, 5, 6, 7]),
        ("irrelevant-flag", (a("!page", a("tone", "gate")), 64), [1, 4]),
        ("one-missed", (a("tone", 64), nested, 64), [5]),
        ("contradiction", (a("ink", a("!ink", "gate")), 64), [4, 5]),
        ("exact", (nested, 64), []),
        ("reordered", (a("!page", a("ink", "gate")), 64), []),
        ("earlier-normal", (a("page", 64), a("ink", "gate"), 64), []),
        ("repeated", (a("ink", a("!page", a("ink", "gate"))), 64), []),
        ("no-rarity", (a("ink", "gate"), 64), None),
        ("unspecified-gate", (nested, 64), None),
        ("short-register", (nested, 64), None),
        ("budget", (nested, 64), None),
    ):
        yield 754, tag, body, wrong

    done, next_page = a("ink", "finish"), a("ink", "resume")
    for tag, body, wrong in (
        ("unrelated", (done, a("page", "resume"), 87), [4, 5]),
        ("opposite", (done, a("!ink", "resume"), 87), [4, 5, 6, 7]),
        ("detour", (done, a("ink", "other"), "resume", 87), [4, 5, 6, 7]),
        ("premature", (done, a("page", 87), "resume", 87), [6, 7]),
        ("same-condition", (done, next_page, 87), []),
        ("return-before-task", (a("!ink", 87), "finish", "resume", 87), []),
        ("stricter-task", (a("ink", a("!page", "finish")), next_page, 87), []),
        ("fallthrough", (done, "resume", 87), []),
        ("no-completion", (a("ink", a("!ink", "finish")), "resume", 87), None),
        ("two-continuations", (done, "resume", "other", 87), None),
        ("unspecified-order", (done, a("ink", "other"), "resume", 87), None),
        ("budget", (done, next_page, 87), None),
    ):
        yield 705, tag, body, wrong


def _policy(code, tag, roles):
    if code == 392:
        policy = dict(kind="report", throughResult=tag != "other-channel", errorCodes=[51, 56],
                      ordinaryCodes=[2, 56] if tag == "ambiguous-codes" else [2],
                      cases=[False, False, True, True, True, True, True, True])
    elif code == 754:
        policy = dict(kind="check", declaredInfrequent=tag != "no-rarity",
                      gates=[] if tag == "unspecified-gate" else [roles["gate"]],
                      cases=[False, False, False, False, True, True, False, False])
    else:
        targets = [roles["resume"]]
        if tag == "two-continuations":
            targets.append(roles["other"])
        policy = dict(kind="resume", completion=roles["finish"], destinations=targets,
                      nextAction=tag != "unspecified-order")
    if tag == "short-register":
        policy["cases"].pop()
    return policy


def _signature(ext, parameters):
    if ext == "py":
        return ("# 彩笔\ndef dab():\n    pass\n\n",
                "def paint(" + ", ".join(p + ": bool" for p in parameters) + ") -> int:")
    if ext == "go":
        return ("package drawing\n// 彩笔\nfunc dab() {}\n",
                "func paint(" + ", ".join(p + " bool" for p in parameters) + ") int {")
    if ext == "rs":
        return ("// 彩笔\nfn dab() {}\n",
                "fn paint(" + ", ".join(p + ": bool" for p in parameters) + ") -> i32 {")
    if ext in {"c", "cpp", "java"}:
        typ = {"c": "_Bool", "cpp": "bool", "java": "boolean"}[ext]
        pre = "class Drawing {\nstatic void dab() {}" if ext == "java" else "void dab(void) {}"
        return ("// 彩笔\n" + pre + "\n",
                ("static " if ext == "java" else "") + "int paint(" +
                ", ".join(typ + " " + p for p in parameters) + ") {")
    js = ext == "js"
    args = ", ".join(p + ("" if js else ": boolean") for p in parameters)
    return ("// 彩笔\nfunction dab()" + ("" if js else ": void") + " {}\n",
            "function paint(" + args + ")" + ("" if js else ": number") + " {")


def _program(ext, arity, body):
    pre, header = _signature(ext, _FLAGS[:arity])
    source = pre + header
    anchors, parameters, blocks, leaves, roles = [], [], [], [], {}

    def site(text, offset=0, selector=None):
        raw = source.encode()
        start = raw.index(text.encode(), offset)
        end = start + len(text.encode())
        if selector:
            anchors.append([selector + "-" + ext, start, end])
        return dict(line=1 + raw[:start].count(b"\n"), byteOffset=dict(start=start, end=end))

    for name in _FLAGS[:arity]:
        parameters.append(site(name, len(pre.encode()), "flag"))

    def emit(plan, level=1):
        nonlocal source
        indent = "    " * level
        for item in plan:
            source += "\n" + indent
            start = len(source.encode())
            if isinstance(item, tuple):
                guard, children = item
                name = guard.lstrip("!")
                expr = ("not " + name if ext == "py" else "!" + name) if guard.startswith("!") else name
                test = expr if ext in {"py", "rs", "go"} else "(" + expr + ")"
                source += "if " + test + (":" if ext == "py" else " {")
                node = dict(kind="branch", site=site(test, start), inner=site(expr, start),
                            flag=site(name, start, "flag"), variable=_FLAGS.index(name),
                            sense=not guard.startswith("!"))
                blocks.append(node)
                emit(children, level + 1)
                node["skip"] = len(blocks)
                if ext != "py":
                    source += "\n" + indent + "}"
            else:
                suffix = "" if ext in {"go", "py"} else ";"
                if isinstance(item, int):
                    text = "return " + str(item) + ("" if ext == "rs" else suffix)
                    source += "return " + str(item) + suffix
                    node = dict(kind="return", site=site(text, start, "leave"),
                                literal=site(str(item), start, "code"), value=item)
                else:
                    source += "dab()" + suffix
                    roles[item] = len(leaves)
                    node = dict(kind="statement", site=site("dab()", start, "mark"),
                                statement=site("dab()" + suffix, start))
                node["leaf"] = len(leaves)
                leaves.append(len(blocks))
                blocks.append(node)

    # Three unconditionally *tested* inputs have one guarded observation
    # each. They are orthogonal to the externally designated business gate.
    emit(tuple(_arm(name, "bit" + str(i)) for i, name in enumerate(_FLAGS[:3])) + body)
    if ext != "py":
        source += "\n}"
    whole = site(source[len(pre):], len(pre.encode()), "unit")
    source += "\n}\n" if ext == "java" else "\n"
    require(len(anchors) == len(set(map(tuple, anchors))), "ambiguous classroom positions")
    return (dict(file="Drawing." + ext, source=source, function=whole, anchors=sorted(anchors)), roles,
            dict(blocks=blocks, leaves=leaves, parameters=parameters))


def paper(ledger):
    """Finite paper walk independent of the public graph and transition tables."""
    if len(ledger["parameters"]) != 3:
        return []
    answer = []
    for ordinal, flags in enumerate(_CUBE):
        taken, visits, actions = [], [], []
        i = 0
        while i < len(ledger["blocks"]):
            node = ledger["blocks"][i]
            visits.append(i)
            if node["kind"] == "branch":
                enters = flags[node["variable"]] == node["sense"]
                taken.append(enters)
                i = i + 1 if enters else node["skip"]
                continue
            if node["leaf"] >= 3:
                actions.append(node["leaf"])
            if node["kind"] == "return":
                answer.append(dict(row=ordinal, inputs=flags, trail=visits, tests=taken,
                                   actions=actions, result=node["value"]))
                break
            i += 1
        else:
            raise ValueError("input without a terminal result")
    return answer


def _question(ext, seq, code, tag, body, wrong):
    stress = tag == "budget"
    q, roles, ledger = _program(ext, 7 if stress else 3, body)
    leaves = [ledger["blocks"][i] for i in ledger["leaves"]]
    order = list(range(len(leaves)))
    if seq % 2:
        order.reverse()
    events = []
    for i in order:
        # No branch outcome or result value enters the contract. Bits encode
        # only the parameters. Each subsequent action is an identity event.
        bit = (4 >> i) if i < 3 else 0
        events.append(dict(**leaves[i]["site"]["byteOffset"], next=[s | bit for s in range(8)]))
    spec = dict(initial=0, events=events, phase="exit", allowed=list(range(8)))
    if ext == "js":
        spec.update(booleanInputs=True)
    q.update(contract=spec, policy=_policy(code, tag, roles),
             literals=[row["literal"] for row in leaves if row["kind"] == "return"])
    key = digest(q)
    y = dict(id=key, family=tag, cwe=code, stress=stress, order=order, **ledger,
             paths=paper(ledger), wrong=wrong, changed=None if wrong is None else bool(wrong))
    return dict(id=key, **q), y


def freeze():
    questions, labels = [], []
    for ext in LANG:
        for i, plan in enumerate(_plans()):
            q, y = _question(ext, i, *plan)
            questions.append(q)
            labels.append(y)
    require(len(questions) == len({q["id"] for q in questions}), "duplicate requirement")
    return questions, labels


def source_id(q):
    return digest([q["file"], q["source"]])


def population(questions):
    items = {}
    for q in questions:
        key = source_id(q)
        file = "panel" + key[:20] + "." + q["file"].rsplit(".", 1)[1]
        entry = key, q["source"], q["anchors"]
        require(items.setdefault(file, entry) == entry, "different lexical inventory")
    return items
