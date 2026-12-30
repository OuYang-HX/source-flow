"""Original classroom drawings and a finite paper ledger. No analyzer imports."""
from __future__ import annotations

from hashlib import sha256
import json

NAMES = {771: "active-loan-loses-every-eligible-local-ticket-before-cutoff",
         775: "drawing-document-handle-still-due-at-normal-exit",
         413: "exclusive-use-lacks-same-ticket-authority-on-either-side"}
LANG = {"java": "java", "py": "python", "go": "go", "rs": "rust", "js": "javascript",
        "ts": "typescript", "ets": "arkts", "tsx": "tsx", "c": "c", "cpp": "cpp"}
SELECTORS = {}
for ext in LANG:
    SELECTORS["member-" + ext] = {"java": "method_declaration", "py": "function_definition",
                                  "c": "function_definition", "cpp": "function_definition",
                                  "rs": "function_item"}.get(ext, "function_declaration")
    SELECTORS["step-" + ext] = {"py": "call", "java": "method_invocation"}.get(ext, "call_expression")
    SELECTORS["local-" + ext] = "identifier"
    SELECTORS["tag-" + ext] = {"java": "decimal_integer_literal", "go": "int_literal", "py": "integer",
                               "rs": "integer_literal", "c": "number_literal", "cpp": "number_literal"}.get(ext, "number")

# Transition rows belong only to the request. The independent ledger below
# uses the meanings of the actions and never looks up one of these rows.
_SCHEMES = {
    771: {"issue": [1, 1], "give": [0, 0], "check": [0, 1]},
    775: {"start": [1, 1, 1, 1], "end": [0, 2, 2, 3], "give": [0, 3, 0, 3]},
    413: {"take": [1, 1], "drop": [0, 0], "use": [0, 1], "late": [1, 1], "stop": [0, 0]},
}
_SLOTS = ("first", "other", "spare", "hand")


def encoded(x):
    return (json.dumps(x, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def digest(x):
    return sha256(encoded(x)).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def _site(source, token, start=0):
    raw = source.encode()
    pos = raw.index(token.encode(), start)
    return dict(line=1 + raw[:pos].count(b"\n"), byteOffset=dict(start=pos, end=pos + len(token.encode())))


def _cases():
    # A word with '=' copies one local to another. A slash separates the
    # external marker role from its argument. A leading + or - is a guard
    # on the same flag. '?' is a deliberate non-Boolean-parameter condition.
    for key, actions, changed in (
        ("forgot", "first=other", True),
        ("reused", "spare=first first=other spare=first", True),
        ("late-copy", "first=other spare=first hand=spare", True),
        ("one-copy", "spare=first first=other", False),
        ("two-copies", "spare=first hand=spare first=other spare=other", False),
        ("returned", "give/first first=other", False),
        ("sometimes", "+spare=first first=other", True),
        ("same-guard", "+spare=first +first=other", False),
        ("different-guard", "+spare=first -first=other", True),
        ("merge", "+spare=first +spare=other first=other", True),
        ("hidden-copy", "first=other", None),
        ("automatic", "first=other", None),
        ("duplicate", "first=other", None),
    ):
        yield 771, key, "issue/first " + actions + " check/hand", changed

    for key, actions, changed in (
        ("deadline", "end/hand", True),
        ("other-handle", "end/hand give/other", True),
        ("recycled", "end/hand hand=other give/hand", True),
        ("original", "end/hand give/first", False),
        ("alias", "end/hand give/hand", False),
        ("relay", "end/hand spare=hand hand=other give/spare", False),
        ("partial", "end/hand +hand=other give/hand", True),
        ("linked", "end/hand +spare=hand +hand=spare give/hand", False),
        ("complement", "end/hand +give/hand -give/first", False),
        ("early", "give/hand end/hand", None),
        ("different-end", "end/other give/hand", None),
        ("untyped", "end/hand", None),
    ):
        yield 775, key, "start/first hand=first " + actions, changed

    for key, actions, changed in (
        ("absent", "use/hand", True),
        ("too-late", "use/hand take/first", True),
        ("wrong-ticket", "take/other use/hand", True),
        ("released", "take/first drop/hand use/hand", True),
        ("at-entry", "late/hand", True),
        ("at-exit", "take/first stop/hand", True),
        ("bracketed", "take/first use/hand drop/first", False),
        ("moved", "spare=hand take/spare hand=other use/first", False),
        ("overwritten", "take/hand first=other use/hand", False),
        ("partial", "take/first +hand=other use/hand", True),
        ("same-guard", "+hand=other take/hand +first=other use/first", False),
        ("absent-requirement", "use/hand", None),
        ("unmodeled-guard", "?take/first use/hand", None),
        ("duplicate", "take/other use/hand", None),
    ):
        yield 413, key, "hand=first " + actions, changed


def _header(ext, flag):
    if ext == "py":
        return "# 画具\ndef stamp(item):\n    pass\n\n", "def paint(" + ("turn: bool" if flag else "") + "):"
    if ext == "go":
        return "package drawing\n// 画具\nfunc stamp(item int) {}\n", "func paint(" + ("turn bool" if flag else "") + ") {"
    if ext == "rs":
        return "// 画具\nfn stamp(item: i32) {}\n", "fn paint(" + ("turn: bool" if flag else "") + ") {"
    if ext in ("c", "cpp", "java"):
        param = ("_Bool turn" if ext == "c" else "boolean turn" if ext == "java" else "bool turn") if flag else (
            "" if ext == "java" else "void")
        prefix = "class Drawing {\n" if ext == "java" else ""
        mods = "static " if ext == "java" else ""
        return ("// 画具\n" + prefix + mods + "void stamp(int item) {}\n", mods + "void paint(" + param + ") {")
    param = "turn" if ext == "js" else "turn: boolean"
    signature = "(item) {}" if ext == "js" else "(item: number): void {}"
    return ("// 画具\nfunction stamp" + signature + "\n",
            "function paint(" + (param if flag else "") + ")" + ("" if ext == "js" else ": void") + " {")


def _statement(ext, left, rhs, declaration):
    if rhs is None:
        return f"stamp({left})"
    if not declaration or ext == "py":
        return f"{left} = {rhs}"
    if ext == "go":
        return f"{left} := {rhs}"
    prefix = "let mut " if ext == "rs" else "int " if ext in ("java", "cpp", "c") else "let "
    return prefix + left + " = " + rhs


def _write(ext, code, family, actions, backwards):
    words = actions.split()
    flag = any(word[0] in "+-" for word in words)
    pre, header = _header(ext, flag)
    program = pre + header
    origins, locals_, events, steps, anchors = [], [], [], [], []
    formal = [_site(program, "turn")] if flag else []

    def mark(name, site):
        spot = site["byteOffset"]
        anchors.append([name + "-" + ext, spot["start"], spot["end"]])

    if formal:
        mark("local", formal[0])
    first, second = {771: ("41", "67"), 775: ("38", "94"), 413: ("26", "83")}[code]
    fields = ["first=" + first, "other=" + (first if family == "duplicate" else second),
              "spare=other", "hand=spare"]
    for i, word in enumerate(fields + words):
        guard = word[0] if word[0] in "+-?" else ""
        text = word[len(guard):]
        if "/" in text:
            role, target = text.split("/")
            value = None
        else:
            target, value = text.split("=")
            role = "origin" if value.isdecimal() else "copy"
        if guard:
            condition = {"+": "turn", "-": "not turn" if ext == "py" else "!turn", "?": "first == other"}[guard]
            if ext == "py":
                program += "\n    if " + condition + ":"
            elif ext in {"go", "rs"}:
                program += "\n    if " + condition + " {"
            else:
                program += "\n    if (" + condition + ") {"
        program += "\n" + ("        " if guard else "    ")
        cursor = len(program.encode())
        statement = _statement(ext, target, value, i < 4)
        program += statement + ("" if ext in ("go", "py") else ";")
        loc = _site(program, target, cursor)
        mark("local", loc)
        step = dict(guard=guard, role=role, slot=_SLOTS.index(target), location=loc)
        if i < 4:
            locals_.append(loc)
        if value is None:
            call = _site(program, statement, cursor)
            mark("step", call)
            step.update(event=len(events), call=call)
            events.append(dict(role=role, site=call))
        else:
            read = _site(program, value, loc["byteOffset"]["end"])
            if role == "origin":
                mark("tag", read)
                step.update(ticket=len(origins))
                origins.append(read)
            else:
                mark("local", read)
                step.update(source=_SLOTS.index(value), read=read)
        if guard and ext != "py":
            program += "\n    }"
        steps.append(step)

    function = program[len(pre):] + ("" if ext == "py" else "\n}")
    source = pre + function + "\n" + ("}\n" if ext == "java" else "")
    whole = _site(source, function)
    mark("member", whole)
    phase = {771: "before", 775: "exit", 413: "after"}[code]
    chosen = next((i for i, e in enumerate(events) if e["role"] in {"check", "use", "late", "stop"}), None)
    target = events[chosen]["site"] if chosen is not None else whole
    event_order = list(range(len(events)))
    ticket_order = [0, 1]
    if backwards:
        ticket_order.reverse()
        event_order.reverse()
    assertion = dict(tickets=[origins[i]["byteOffset"] for i in ticket_order],
                     events=[dict(**events[i]["site"]["byteOffset"], next=_SCHEMES[code][events[i]["role"]])
                             for i in event_order], initial=0, allowed=[0] if code == 775 else [0, 1], phase=phase)
    roles = {role: event_order.index(i) for i, e in enumerate(events) if (role := e["role"]) in {"issue", "start", "end"}}
    if chosen is not None:
        roles["point"] = event_order.index(chosen)
    if code == 771:
        policy = dict(kind="active", allLocal=family != "hidden-copy", requiresToken=family != "automatic")
    elif code == 775:
        policy = dict(kind="document", handle=None if family == "untyped" else "sheet", returnBy="normal-exit")
    else:
        policy = dict(kind="exclusive", required=None if family == "absent-requirement" else True,
                      ordinaryGuards=family != "unmodeled-guard")
    policy["roles"] = roles
    q = dict(file="Drawing." + ext, source=source, site=target, contract=assertion, policy=policy,
             anchors=sorted(anchors), jsBoolean=ext == "js" and flag)
    y = dict(cwe=code, family=family, steps=steps, slots=locals_, tickets=origins, parameters=formal,
             function=whole, chosen=chosen, order=event_order, ticketOrder=ticket_order)
    return q, y


def paper(y):
    """Run the abstract ledger, never the source. Capture each distinct prefix."""
    if y["family"] in {"duplicate", "unmodeled-guard"}:
        return []
    outcomes = []
    for turn in (False, True) if y["parameters"] else (None,):
        env = [None] * len(y["slots"])
        status = ["free", "free"]
        names = {"free": 0, "live": 1, "due": 2, "premature": 3}
        previous, trail = [None] * len(y["order"]), []

        def state():
            return dict(env=env.copy(), vector=[names[t] for t in status], recent=previous.copy())

        for i, step in enumerate(y["steps"]):
            if step["guard"] == "+" and not turn or step["guard"] == "-" and turn:
                continue
            trail.append(i)
            slot, role = step["slot"], step["role"]
            if role == "origin":
                env[slot] = step["ticket"]
            elif role == "copy":
                env[slot] = env[step["source"]]
            else:
                before = state()
                token = env[slot]
                assert token is not None
                if role in ("issue", "start", "take", "late"):
                    status[token] = "live"
                elif role == "give":
                    if y["cwe"] == 775 and status[token] == "live":
                        status[token] = "premature"
                    else:
                        status[token] = "free"
                elif role == "end":
                    if status[token] == "live":
                        status[token] = "due"
                elif role in ("drop", "stop"):
                    status[token] = "free"
                else:
                    require(role in ("check", "use"), "unknown marker")
                previous[step["event"]] = token
                if step["event"] == y["chosen"]:
                    break
        else:
            require(y["chosen"] is None, "unvisited required prefix")
            before = state()
        outcomes.append(dict(inputs=[] if turn is None else [turn], steps=trail,
                             before=before, after=state()))
    return outcomes


def freeze():
    questions, labels = [], []
    for ext in LANG:
        for number, (code, family, actions, expected) in enumerate(_cases()):
            q, y = _write(ext, code, family, actions, number % 2 == 1)
            key = digest(q)
            questions.append(dict(q, id=key))
            labels.append(dict(y, id=key, changed=expected, paths=paper(y)))
    require(len(questions) == len({q["id"] for q in questions}), "repeated requirement")
    return questions, labels


def source_id(q):
    return digest([q["file"], q["source"]])


def population(questions):
    files = {}
    for q in questions:
        key = source_id(q)
        name = "drawing" + key[:20] + "." + q["file"].rsplit(".", 1)[1]
        item = key, q["source"], q["anchors"]
        require(files.setdefault(name, item) == item, "ambiguous syntax inventory")
    return files
