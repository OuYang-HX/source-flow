"""Compare title lengths before and after one explicitly bounded prefix."""
from collections import Counter

from . import caption_window_cards, site_trial
from .replay import _check
from .scaling import HERE


ROOT = HERE / "results" / "caption_window"
MODELS = {"window": 222}
HEADS = {
    "java": ("java", "class Board { static void draw()", "String", "int"),
    "python": ("py", "def draw():", "", ""),
    "javascript": ("js", "function draw()", "let", "let"),
    "go": ("go", "package board\nfunc draw()", "", ""),
    "rust": ("rs", "fn draw()", "let", "let"),
    "c": ("c", "void draw(void)", "const char *", "int"),
    "cpp": ("cpp", "void draw()", "std::string", "int"),
    "sql": ("sql", "", "", ""),
}
HEADS.update({lang: (ext, "function draw(): void", "string", "number")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
KINDS = {"java": "method_invocation", "py": "call", "sql": "invocation"}
RULES = {"site-" + ext: KINDS.get(ext, "call_expression") for ext, *_ in HEADS.values()}


def _lengths(text):
    return len(text), len(text.encode("utf-16-le")) // 2, len(text.encode("utf-8"))


def _unit(lang):
    if lang in ("python", "sql"):
        return 0
    if lang in ("java", "javascript", "typescript", "tsx", "arkts"):
        return 1
    return 2


def render(lang, text, form, limit):
    ext, head, string, integer = HEADS[lang]
    py = lang == "python"
    end = "" if py or lang == "go" else ";"
    if lang == "sql":
        value = f"'{text}'"
        if form == "opaque-text":
            value = f"tint({value})"
        elif form == "opaque-length":
            value = f"wash({value})"
        selected = f"substr({value},1,{limit})"
        prefix, suffix = "SELECT ", ";\n"
    else:
        lines = [head if py else head + " {"]

        def local(kind, name, value):
            if ext in ("ts", "tsx", "ets"):
                lhs = f"let {name}: {kind}"
            elif kind:
                lhs = kind + ("" if kind.endswith("*") else " ") + name
            else:
                lhs = name
            assign = " := " if lang == "go" else " = "
            lines.append("    " + lhs + assign + value + end)

        value = f'"{text}"'
        if form == "opaque-text":
            value = f"tint({value})"
        if form in ("copy", "copy-length"):
            local(string, "title", value)
            value = "title"
        local(string, "a", value)
        n = str(limit)
        if form in ("length", "copy-length", "opaque-length"):
            local(integer, "n", "width()" if form == "opaque-length" else n)
            n = "n"
        expr = {"java": f"a.substring(0, {n})", "python": f"a[:{n}]", "go": f"a[:{n}]",
                "rust": f"&a[..{n}]", "c": f"clip(a, {n})", "cpp": f"a.substr(0, {n})"}
        selected = "emit(" + expr.get(lang, f"a.slice(0, {n})") + ")"
        prefix = "\n".join(lines) + "\n    "
        suffix = end + "\n" + ("" if py else "}\n") + ("}\n" if lang == "java" else "")
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    counts, rows = Counter(), {}
    for split, cards in caption_window_cards.cards().items():
        for name, text, retained, form, hand in cards:
            if hand is not None:
                _check(text.startswith(retained), "invalid title boundary: " + name)
                _check(hand == tuple(zip(_lengths(text), _lengths(retained), strict=True)),
                       "title unit counts: " + name)
            for lang, (ext, *_) in HEADS.items():
                original, result = hand[_unit(lang)] if hand is not None else (None, None)
                label = "unknown" if hand is None else "present" if result < original else "absent"
                counts[lang, split, label] += 1
                source, start, end = render(lang, text, form, result if hand is not None else 1)
                options = dict(expect="complete", argument=0)
                if lang == "c":
                    options["prefix"] = "clip"
                elif lang == "sql":
                    options = dict(expect="complete", dialect="sqlite")
                key = "-".join(("window", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="window", split=split,
                                 fact="text_window", options=options, expected=label,
                                 originalLength=original, resultLength=result,
                                 group="regular" if hand is not None else "protection")
    _check(counts == {(lang, split, label): n for lang in HEADS
                      for split in ("calibration", "heldout")
                      for label, n in (("present", 2), ("absent", 2), ("unknown", 1))},
           "changed title inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 110,
           "repeated title example")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"]
            and f["originalLength"] == c["originalLength"] and f["resultLength"] == c["resultLength"])


trial = site_trial.Trial(script=__file__, dependencies=(caption_window_cards,), models=MODELS,
                         rules=RULES, prefix="site", queue="text-window", tasks=tasks,
                         witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
