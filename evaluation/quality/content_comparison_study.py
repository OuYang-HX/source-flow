"""Whole identity comparisons under a supplied deep palette equality rule."""
from collections import Counter
import json

from . import content_comparison_cards, site_trial
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "content_comparison"
MODELS = {"contents": 595}
HEADS = {
    "java": ("java", "class Board { static boolean compare() {"),
    "python": ("py", "def compare():"),
    "javascript": ("js", "function compare() {"),
}
HEADS.update({lang: (ext, "function compare(): boolean {")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
RULES = {"site-" + ext: "comparison_operator" if lang == "python" else "binary_expression"
         for lang, (ext, _) in HEADS.items()}


def _oracle(steps):
    """Use fresh Python lists for allocations, preserving only explicit aliases."""
    env = {}

    def read(term):
        if isinstance(term, list):
            return [read(element) for element in term]
        if type(term) is int:
            _check(0 <= term <= 30, "unexpected pigment number")
            return term
        if "[" in term:
            name, index = term[:-1].split("[")
            return env[name][int(index)]
        return env[term]

    for target, term in steps:
        if isinstance(term, str) and term.endswith("()"):
            return None
        value = read(term)
        if "[" in target:
            name, index = target[:-1].split("[")
            env[name][int(index)] = value
        else:
            env[target] = value
    return env["a"] is env["b"], env["a"] == env["b"]


def render(lang, steps, negate):
    _, head = HEADS[lang]
    py, java = lang == "python", lang == "java"
    lines, types = [head], {}
    end = "" if py else ";"
    for target, term in steps:
        if isinstance(term, list):
            base = "int" if java else "number"
            element = base if type(term[0]) is int else types[term[0]]
            kind = element + "[]"
            items = ", ".join(map(str, term))
            expr = "new " + kind + "{" + items + "}" if java else "[" + items + "]"
        else:
            expr = str(term)
            if "[" not in target:
                name, index, _ = expr.partition("[")
                kind = types[name][:-2] if index else types[name]
        lhs = target
        if "[" not in target:
            if target in types:
                _check(types[target] == kind, "changed palette type")
            else:
                types[target] = kind
                if java:
                    lhs = kind + " " + target
                elif not py:
                    lhs = "let " + target
                    if lang != "javascript":
                        lhs += ": " + kind
        lines.append(f"    {lhs} = {expr}{end}")
    ops = ("is", "is not") if py else ("==", "!=") if java else ("===", "!==")
    selected = "a " + ops[negate] + " b"
    prefix = "\n".join(lines) + "\n    return "
    suffix = end + "\n" + ("" if py else "}\n") + ("}\n" if java else "")
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    rows, counts = {}, Counter()
    for split, cards in content_comparison_cards.cards().items():
        for name, negate, steps, hand in cards:
            _check(_oracle(steps) == hand, "palette equality label: " + name)
            identity = contents = None
            label = "unknown"
            if hand is not None:
                identity, contents = hand
                # Negation flips both answers, preserving disagreement.
                label = "present" if identity != contents else "absent"
            counts[split, label] += 1
            for lang, (ext, _) in HEADS.items():
                source, start, end = render(lang, steps, negate)
                key = "-".join(("contents", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="contents", split=split,
                                 fact="object_comparison", options=dict(expect="contents", helpers="locals"),
                                 expected=label, identityEqual=identity, contentsEqual=contents,
                                 group="regular" if hand is not None else "protection")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed palette comparison inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 120,
           "repeated palette comparison")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"]
            and f["identityEqual"] is c["identityEqual"]
            and f["contentsEqual"] is c["contentsEqual"])


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(content_comparison_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="object-comparison", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
