"""Conditional availability of a classroom brush at a whole call."""
from collections import Counter
from itertools import product

from . import optional_paints_cards, site_trial
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "optional_paints"
MODELS = {"presence": 690}
HEADS = {
    "java": ("java", "class Board { static void draw()"),
    "python": ("py", "def draw():"),
    "javascript": ("js", "function draw()"),
    "go": ("go", "package board\nfunc draw()"),
    "rust": ("rs", "fn draw()"),
    "c": ("c", "void draw(void)"),
    "cpp": ("cpp", "void draw()"),
}
HEADS.update({lang: (ext, "function draw(): void")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")
         for ext, _ in HEADS.values()}


def _steps(items, nested=False):
    for item in items:
        if isinstance(item, tuple):
            _, yes, no = item
            yield from _steps(yes, True)
            yield from _steps(no, True)
        else:
            _check(not nested or not item.startswith("pick "), "expected a top-level pick")
            yield item.split()


def _reference(steps):
    """Each provider occurrence consumes one independent presence bit."""
    tokens = list(_steps(steps))
    n = sum(t[0] == "pick" for t in tokens)
    _check(1 <= n <= 3 and sum(t[0] == "emit" for t in tokens) == 1, "unexpected brush sites")
    reached = missing = 0
    for row in product((False, True), repeat=n):
        env, bits, pending = {}, iter(row), list(steps)
        while pending:
            item = pending.pop(0)
            if isinstance(item, tuple):
                guard, yes, no = item
                test, var = guard.split()
                _check(test in ("some", "none"), "unexpected presence predicate")
                pending[:0] = yes if env[var] == (test == "some") else no
                continue
            op, *args = item.split()
            if op == "return":
                break
            if op == "pick":
                env[args[0]] = next(bits)
            elif op == "copy":
                env[args[0]] = env[args[1]]
            elif op == "emit":
                reached += 1
                missing += not env[args[0]]
                break
            else:
                return None
    _check(reached > 0, "unreachable brush observation")
    return reached, missing


def _predicate(lang, guard):
    test, var = guard.split()
    some = test == "some"
    if lang == "python":
        return var + (" is not None" if some else " is None")
    if lang == "rust":
        return var + (".is_some()" if some else ".is_none()")
    null = {"c": "0", "cpp": "nullptr", "go": "nil"}.get(lang, "null")
    op = "!=" if some else "=="
    if lang in ("javascript", "typescript", "tsx", "arkts"):
        op += "="
    expr = f"{var} {op} {null}"
    return expr if lang == "go" else "(" + expr + ")"


def render(lang, steps):
    _, head = HEADS[lang]
    py = lang == "python"
    end = "" if py or lang == "go" else ";"
    lines = [head if py else head + " {"]
    writes = Counter(t[1] for t in _steps(steps) if t[0] not in ("return", "emit"))
    names = set()
    targets = []

    def statement(step):
        op, *args = step.split()
        if op == "return":
            return op
        var = args[0]
        if op == "emit":
            targets.append(f"emit({var})")
            return targets[0]
        if op == "pick":
            value = "pick()"
        elif op == "copy":
            value = args[1]
        else:
            value = f"{op}({var})"
        if var in names or py:
            return f"{var} = {value}"
        names.add(var)
        if lang == "go":
            return f"{var} := {value}"
        if lang == "rust":
            prefix = "let mut " if writes[var] > 1 else "let "
        else:
            prefix = {"c": "int *", "cpp": "int *", "java": "Object "}.get(lang, "let ")
        annotation = ": Object | null" if lang in ("typescript", "tsx", "arkts") else ""
        return prefix + var + annotation + " = " + value

    def block(items, indent):
        for item in items:
            if isinstance(item, str):
                lines.append(indent + statement(item) + end)
                continue
            guard, yes, no = item
            lines.append(indent + "if " + _predicate(lang, guard) + (":" if py else " {"))
            block(yes, indent + "    ")
            if no:
                lines.append(indent + ("else:" if py else "} else {"))
                block(no, indent + "    ")
            if not py:
                lines.append(indent + "}")

    block(steps, "    ")
    if not py:
        lines.append("}")
    if lang == "java":
        lines.append("}")
    source = "\n".join(lines) + "\n"
    target, = targets
    start = source.encode().index(target.encode())
    return source, start, start + len(target.encode())


def tasks():
    counts, rows = Counter(), {}
    for split, cards in optional_paints_cards.cards().items():
        for name, steps, hand in cards:
            _check(_reference(steps) == hand, "brush counts: " + name)
            reached, missing = hand if hand is not None else (None, None)
            label = "unknown" if hand is None else "present" if missing else "absent"
            counts[split, label] += 1
            for lang, (ext, _) in HEADS.items():
                source, start, end = render(lang, steps)
                key = "-".join(("presence", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="presence", split=split,
                                 fact="optional_value", options=dict(provider="pick", argument=0),
                                 expected=label, reachedCount=reached, missingCount=missing,
                                 group="regular" if hand is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed optional brush inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 200,
           "repeated optional brush example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"]
            and f["reachedCount"] == c["reachedCount"] and f["missingCount"] == c["missingCount"])


trial = site_trial.Trial(script=__file__, dependencies=(optional_paints_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="optional-value", tasks=tasks,
                         witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
