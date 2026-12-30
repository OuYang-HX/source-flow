"""Independent post-implementation classroom contracts and selectors.

Only inert syntax is supplied to Inspector. Roles and intended outcomes are
external. A site can count at most once. Different types of evidence never
share a location. These exercises are not a holdout.
"""
from __future__ import annotations

from collections import Counter
from itertools import product

from . import classroom_positions as locations, lifecycle
from .replay import _check, _json
from .structural import _sha

NAMES = {128: "step-must-not-cross-signed-maximum", 253: "handle-every-negative-status",
         404: "restore-one-borrowed-item-before-republication",
         459: "remove-transient-drawing-on-each-exit",
         460: "restore-palette-after-explicit-throw",
         755: "acknowledge-then-cancel-on-handled-condition",
         839: "do-not-accept-coordinate-below-required-lower-bound"}
SELECTORS = {"scope-rs": "function_item", "step-rs": "expression_statement",
             "step-java": "expression_statement", "step-py": "expression_statement",
             "raise-java": "throw_statement", "raise-py": "raise_statement",
             "scope-java": "method_declaration", "math-java": "binary_expression",
             "call-java": "method_invocation"}
# Truth tables are indexed by (false,false), (false,true), (true,false), (true,true).
_CONDITIONS = (("left", "left", "0011"), ("right", "right", "0101"),
               ("!left", "not left", "1100"), ("!right", "not right", "1010"),
               ("left || right", "left or right", "0111"),
               ("left && right", "left and right", "0001"),
               ("left == right", "left == right", "1001"),
               ("left || !right", "left or not right", "1011"))


def _rust(code, plan):
    # Preserve the locked event sequences, change only the syntax.
    task = lifecycle._render("js", code, plan)
    raw = task["source"].encode()

    def prefix(i):
        return (raw[:i].replace(b"function ", b"fn ")
                .replace(b"scene(left, up)", b"scene(left: bool, up: bool)")
                .replace(b"if (left)", b"if left").replace(b"if (up)", b"if up"))

    loc = lambda i: len(prefix(i))
    for row in task["contract"]["events"]:
        row["start"], row["end"] = loc(row["start"]), loc(row["end"])
    task.update(file="Studio.rs", source=prefix(len(raw)).decode(), span=list(map(loc, task["span"])))
    bad = [lifecycle._violation(code, word) for word in lifecycle._words(plan)]
    status = "none" if all(bad) else "mixed" if any(bad) else "all"
    expected = [("scope-rs", *task["span"])]
    expected.extend(("step-rs", r["start"], r["end"]) for r in task["contract"]["events"])
    return dict(fact="event_protocol", **task, required=expected), dict(status=status, bad=any(bad))


def _cleanup(code, ext, test):
    # The initiating event occurs exactly when left is true. The four
    # independently labelled Boolean assignments include two skipped inputs.
    java = ext == "java"
    actors = {404: ("borrow", "restore", "republish"), 459: ("draft", "erase"),
              460: ("resetPalette",), 755: ("acknowledge", "cancel")}[code]
    checks = test[0 if java else 1]
    text = ("// 绘图\nclass Chart {\n" if java else "# 绘图\n")
    for actor in actors:
        text += ("    static void "+actor+"() {}\n" if java else "def "+actor+"(): pass\n")
    text += ("    static void draw(boolean left, boolean right) {\n" if java
             else "def draw(left: bool, right: bool):\n")
    depth, locs = (2 if java else 1), []

    def line(item, *, mark=None):
        nonlocal text
        text += "    "*depth
        start = len(text.encode())
        text += item
        if mark:
            locs.append((mark+"-"+ext, start, len(text.encode())))
        text += "\n"

    def begin(heading):
        nonlocal depth
        line(heading+(" {" if java else ":"))
        depth += 1

    def end():
        nonlocal depth
        depth -= 1
        if java:
            line("}")

    def visit(name):
        line(name+("();" if java else "()"), mark="step")

    def controlled(name):
        begin("if ("+checks+")" if java else "if "+checks)
        visit(name)
        end()

    begin("if (left)" if java else "if left")
    if code == 404:
        visit("borrow")
        controlled("restore")
        visit("republish")
    elif code == 459:
        visit("draft")
        begin("try")
        begin("if (right)" if java else "if right")
        line("return;" if java else "return")
        end()
        end()
        begin("finally")
        controlled("erase")
        end()
    else:
        begin("try")
        line("throw new IllegalArgumentException();" if java else "raise ValueError()", mark="raise")
        end()
        if code == 755:
            begin("catch (IllegalArgumentException issue)" if java else "except ValueError as issue")
            controlled("acknowledge")
            visit("cancel")
        else:
            begin("finally")
            controlled("resetPalette")
        end()
    end()
    if java:
        text += "    }\n}\n"
    verdicts = [x == "1" for x in test[2][2:]]
    status = "all" if all(verdicts) else "mixed" if any(verdicts) else "none"
    contract = dict(following=[dict(start=a, end=b) for _, a, b in locs[1:]])
    row = dict(file="Chart."+ext, source=text, required=locs, span=list(locs[0][1:]),
               fact="completion_order", contract=contract)
    exits = (["fallthrough", "return"] if code == 459 else
             ["throw", "throw"] if code == 460 else ["fallthrough", "fallthrough"])
    return row, dict(status=status, bad=not all(verdicts), completed=verdicts, exits=exits)


def _arith(code):
    # No operator from the analyzer or its evaluator is used to label a plan.
    if code == 128:
        for step in range(1, 9):
            term = f"count + {step}"
            low = (1 << 31) - 12
            high = low + 3 + (step % 2)*6
            points = list(range(low, high+1))
            value = [x+step for x in points]
            answer = [x if x < 2**31 else x-2**32 for x in value]
            body = "return advance(point);"
            helper = "static int advance(int count) { return "+term+"; }"
            yield body, helper, term, points, answer, value != answer
    elif code == 253:
        # Per this protocol -2 and -1 are both failure returns. 0 and 1
        # are successful. Check for missed failures, not extra handling.
        for check, marked in (("< 0", {-2, -1}), ("<= -1", {-2, -1}), ("== -1", {-1}),
                              ("< -1", {-2}), ("> 0", {1}), ("== 0", {0}),
                              ("== -2", {-2}), (">= 0", {0, 1})):
            helper = "static int readStatus(int sample) { return sample - 2; }"
            body = "int result = readStatus(point); if (result "+check+") return 1; return 0;"
            yield body, helper, "result "+check, list(range(4)), [
                int(n in marked) for n in (-2, -1, 0, 1)], not {-2, -1} <= marked
    else:
        _check(code == 839, "unsupported expected range")
        for lower, guarded in product((0, 2, 7, 12), (True, False)):
            upper = lower+3
            term = "point <= "+str(upper)
            prefix = f"if (point < {lower}) return 0; " if guarded else ""
            body = prefix+"if ("+term+") return 1; return 0;"
            points = list(range(lower-2, upper+3))
            answer = [int(n <= upper and (not guarded or n >= lower)) for n in points]
            yield body, "", term, points, answer, not guarded


def _integer(code, plan):
    body, helper, term, points, values, bad = plan
    method = "static int check(int point) { "+body+" }"
    src = "// 小图\nclass Ruler {\n    "+method+"\n    "+helper+"\n}\n"
    raw = src.encode()

    def where(word):
        token = word.encode()
        _check(raw.count(token) == 1, "ambiguous source selection")
        pos = raw.index(token)
        return pos, pos+len(token)

    span = where(method)
    marks = [("scope-java", *span), ("math-java", *where(term))]
    call = {128: "advance(point)", 253: "readStatus(point)"}.get(code)
    if call:
        marks.append(("call-java", *where(call)))
    return (dict(file="Ruler.java", source=src, span=list(span), required=marks,
                 fact="int_summaries", points=points),
            dict(values=values, bad=bad))


def freeze():
    queries, labels, seen = [], [], set()

    def append(code, item):
        q, gold = item
        ident = _sha(_json(q))
        point = q["file"], q["source"], *q["span"]
        _check(point not in seen, "repeated position")
        seen.add(point)
        queries.append(dict(id=ident, **q))
        labels.append(dict(id=ident, cwe=code, **gold))

    for code, plans in lifecycle._PLANS.items():
        for plan in plans:
            append(code, _rust(code, plan))
    for code, ext, test in product((404, 459, 460, 755), ("java", "py"), _CONDITIONS):
        append(code, _cleanup(code, ext, test))
    for code in (128, 253, 839):
        for plan in _arith(code):
            append(code, _integer(code, plan))
    return queries, labels


def population(queries):
    return {f'Item{i:04d}.'+q["file"].split(".")[-1]: (q["id"], q["source"], q["required"])
            for i, q in enumerate(queries)}


def manifest():
    queries, labels = freeze()
    return dict(queries=_sha(_json(queries)), labels=_sha(_json(labels)), count=len(queries),
                groups=Counter(f'{y["cwe"]}/{y["bad"]}' for y in labels),
                positions=locations.inventory(population(queries), SELECTORS))


def predict(queries, *, reverse=False):
    from jstring import Inspector
    results = []
    for q in queries[::-1] if reverse else queries:
        if q["fact"] == "event_protocol":
            results.append(lifecycle.predict([q])[0])
            continue
        file = q["file"]
        view = Inspector({file: q["source"]})

        def ask(contract):
            return view.assess(file, *q["span"], fact=q["fact"], contract=contract)["facts"][q["fact"]]

        if q["fact"] == "completion_order":
            fact = ask(q["contract"])
            _check(fact == ask(q["contract"]), "unstable exit observation")
            results.append(dict(id=q["id"], fact=fact))
        else:
            entries = [ask(dict(intervals=[[n, n]])) for n in q["points"][::(-1 if reverse else 1)]]
            results.append(dict(id=q["id"], rows=entries[::-1] if reverse else entries))
    return results[::-1] if reverse else results


def _judge_integer(q, y, row):
    values, changed = [], False
    for n, answer in zip(q["points"], row["rows"], strict=True):
        if not answer.get("complete"):
            return "unknown", None
        if (not answer["assumptions"] or answer["inputs"] != 1 or len(answer["values"]) != 1
                or answer["byteOffset"] != dict(zip(("start", "end"), q["span"], strict=True))):
            return "wrong-summary", None
        math = [s for s in answer["sites"] if s["kind"] in {"arithmetic", "branch"} and s["visits"]
                and ("math-java", s["byteOffset"]["start"], s["byteOffset"]["end"]) in q["required"]]
        values.append(answer["values"][0])
        if y["cwe"] == 128:
            if len(math) != 1 or math[0]["visits"] != 1 or math[0]["op"] != "+":
                return "missing-step", None
            changed |= math[0]["math"]["upper"] > (1 << 31)-1
        elif y["cwe"] == 253:
            # Inputs 0 and 1 are precisely the two negative status returns.
            changed |= n in (0, 1) and values[-1] != 1
        else:
            # First two test inputs lie below the explicit minimum.
            changed |= n < q["points"][2] and values[-1] == 1
    return ("conditional" if values == y["values"] and changed == y["bad"] else "wrong-decision"), changed


def judge(q, y, row):
    _check(q["id"] == y["id"] == row["id"], "changed question identity")
    if q["fact"] == "int_summaries":
        return _judge_integer(q, y, row)
    fact = row["fact"]
    if q["fact"] == "event_protocol":
        grade = lifecycle.grade(q, y, row)
    elif not fact["complete"]:
        grade = "unknown"
    else:
        paths = sorted(fact["executions"], key=lambda path: path["inputs"])
        extent = [(s["byteOffset"]["start"], s["byteOffset"]["end"]) for s in fact["anchors"]]
        grade = ("conditional" if fact["assumptions"] and fact["witnesses"] and
                 extent == [(a, b) for _, a, b in q["required"]] and
                 fact["inputCount"] == 4 and fact["entered"] == 2 and fact["status"] == y["status"] and
                 [p["inputs"] for p in paths] == [[True, False], [True, True]] and
                 [p["completion"] for p in paths] == y["exits"] and
                 [p["matched"] == len(extent)-1 for p in paths] == y["completed"] else "wrong-path")
    return grade, fact["status"] in ("mixed", "none") if grade == "conditional" else None
