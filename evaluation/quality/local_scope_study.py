"""Smallest common explicit branch block for a local drawing declaration."""
from collections import Counter
import json

from . import local_scope_cards, site_trial
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "local_scope"
MODELS = {"scope": 1126}
HEADS = {
    "java": ("java", "class Board { static int draw(int x)"),
    "go": ("go", "package board\nfunc draw(x int) int"),
    "rust": ("rs", "fn draw(x: i32) -> i32"),
    "c": ("c", "int draw(int x)"),
    "cpp": ("cpp", "int draw(int x)"),
    "javascript": ("js", "function draw(x)"),
}
HEADS.update({lang: (ext, "function draw(x: number): number")
              for lang, ext in (("typescript", "ts"), ("tsx", "tsx"), ("arkts", "ets"))})
KINDS = {"java": "local_variable_declaration", "go": "short_var_declaration",
         "rs": "let_declaration", "c": "declaration", "cpp": "declaration"}
RULES = {"site-" + ext: KINDS.get(ext, "lexical_declaration") for ext, _ in HEADS.values()}


def _uses(items, path=()):
    """The predicate of an if belongs to the enclosing block, outside both arms."""
    for index, item in enumerate(items):
        if isinstance(item, str):
            if "brush" in item.split():
                yield path, item.startswith("brush = ")
        else:
            condition, yes, no = item
            if "brush" in condition.split():
                yield path, False
            for arm, statements in enumerate((yes, no)):
                yield from _uses(statements, path + ((index, arm),))


def render(lang, initial, steps, mutable):
    ext, head = HEADS[lang]
    end = "" if lang == "go" else ";"
    ecma = ext in ("js", "ts", "tsx", "ets")

    def declaration(name, value, written=False):
        if lang == "go":
            return f"{name} := {value}"
        if lang == "rust":
            kind = "let mut" if written else "let"
        elif ecma:
            kind = "let"
            if ext != "js":
                name += ": number"
        else:
            kind = "int"
        return f"{kind} {name} = {value};"

    prefix = head + " {\n    "
    selected = declaration("brush", initial, mutable)
    lines = [prefix + selected]

    def block(items, indent):
        for item in items:
            if isinstance(item, str):
                if item.startswith("new "):
                    lines.append(indent + declaration(*item[4:].split(" = ")))
                else:
                    lines.append(indent + item + end)
                continue
            test, yes, no = item
            if ecma:
                test = test.replace(" == ", " === ").replace(" != ", " !== ")
            if lang not in ("go", "rust"):
                test = "(" + test + ")"
            lines.append(indent + "if " + test + " {")
            block(yes, indent + "    ")
            if no:
                lines.append(indent + "} else {")
                block(no, indent + "    ")
            lines.append(indent + "}")

    block(steps, "    ")
    lines.append("}")
    if lang == "java":
        lines.append("}")
    start = len(prefix.encode())
    return "\n".join(lines) + "\n", start, start + len(selected.encode())


def tasks():
    rows, counts = {}, Counter()
    for split, cards in local_scope_cards.cards().items():
        for name, initial, steps, status in cards:
            uses = list(_uses(steps))
            _check(any(not written for _, written in uses), "missing brush read: " + name)
            mutable = any(written for _, written in uses)
            first_blocks = {path[:1] for path, _ in uses}
            nested = len(first_blocks) == 1 and () not in first_blocks
            label = "unknown"
            if initial.isdecimal():
                _check(status == ("narrower" if nested else "current"), "scope label: " + name)
                label = "present" if status == "narrower" else "absent"
            else:
                _check(status == "unknown", "expected opaque initializer")
            counts[split, label] += 1
            for lang, (ext, _) in HEADS.items():
                source, start, end = render(lang, initial, steps, mutable)
                key = "-".join(("scope", split, name, lang))
                rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                                 start=start, end=end, model="scope", split=split,
                                 fact="local_scope", options=dict(property="narrower", selection="declaration"),
                                 expected=label, scopeStatus=status,
                                 group="protection" if status == "unknown" else "regular")
    _check(counts == {(split, label): n for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed scope inventory")
    _check(len(rows) == len({(r["language"], r["source"]) for r in rows.values()}) == 180,
           "repeated scope example")
    return rows


def witness(c, f):
    return (f["site"]["file"] == c["file"]
            and f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"] and f["scopeStatus"] == c["scopeStatus"])


class Trial(site_trial.Trial):
    def layer(self, scores):
        return _json([dict(row, previous="pair") for row in json.loads(super().layer(scores))])


trial = Trial(script=__file__, dependencies=(local_scope_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="local-scope", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
