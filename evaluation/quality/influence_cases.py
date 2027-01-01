"""Two independent switches, with handwritten outcomes in row-major order."""

_TYPED = "function paint(amber:boolean, blue:boolean):boolean { return @; }"
_FORMS = {
    "java": ("java", "class Dot { static boolean paint(boolean amber, boolean blue) { return @; } }"),
    "js": ("javascript", "function paint(amber, blue) { return @; }"),
    "ts": ("typescript", _TYPED),
    "tsx": ("tsx", _TYPED),
    "ets": ("arkts", _TYPED),
    "py": ("python", "# 色板\ndef paint(amber, blue): return @"),
    "go": ("go", "package draw\nfunc paint(amber, blue bool) bool { return @ }"),
    "c": ("c", "_Bool paint(_Bool amber, _Bool blue) { return @; }"),
    "cpp": ("cpp", "bool paint(bool amber, bool blue) { return @; }"),
    "rs": ("rust", "fn paint(amber:bool, blue:bool) -> bool { @ }"),
    "sql": ("sql", "SELECT @ FROM dots;"),
}

# Family, expression, allowed inputs, answer, rows for amber false/true[/null].
_BINARY = {
    "calibration": [
        ("both", "amber && blue", 1, "changes", "FF FT"),
        ("keep-blue", "(amber || blue) && blue", 1, "stable", "FT FT"),
        ("either", "amber || blue", 2, "changes", "FT TT"),
        ("keep-amber", "amber || (amber && blue)", 2, "stable", "FF TT"),
        ("amber-only", "amber && !blue", 3, "changes", "FF TF"),
        ("contradiction", "(amber && blue) && !amber", 3, "stable", "FF FF"),
        ("call-right", "amber && mix(blue)", 2, "unknown", None),
    ],
    "heldout": [
        ("implication", "amber || !blue", 1, "changes", "TF TT"),
        ("invert-blue", "!((amber && blue) || blue)", 1, "stable", "TF TF"),
        ("partition", "(amber && blue) || (!amber && blue)", 2, "changes", "FT FT"),
        ("invert-amber", "!(amber && (amber || blue))", 2, "stable", "TT FF"),
        ("different", "(amber || blue) && !(amber && blue)", 3, "changes", "FT TF"),
        ("excluded-middle", "(amber || blue) || !blue", 3, "stable", "TT TT"),
        ("call-left", "mix(amber) || blue", 1, "unknown", None),
    ],
}

_SQL = {
    "calibration": [
        ("both", "amber AND blue", 1, "changes", "FFF FTN FNN"),
        ("keep-blue", "(amber OR blue) AND blue", 1, "stable", "FTN FTN FTN"),
        ("either", "amber OR blue", 2, "changes", "FTN TTT NTN"),
        ("keep-amber", "amber OR (amber AND blue)", 2, "stable", "FFF TTT NNN"),
        ("amber-only", "amber AND NOT blue", 3, "changes", "FFF TFN NFN"),
        ("always-false", "(amber AND blue) AND FALSE", 3, "stable", "FFF FFF FFF"),
        ("call-right", "amber AND mix(blue)", 2, "unknown", None),
    ],
    "heldout": [
        ("implication", "amber OR NOT blue", 1, "changes", "TFN TTT TNN"),
        ("invert-blue", "NOT ((amber AND blue) OR blue)", 1, "stable", "TFN TFN TFN"),
        ("null-blue", "amber OR (blue AND NOT blue)", 2, "changes", "FFN TTT NNN"),
        ("invert-amber", "NOT (amber AND (amber OR blue))", 2, "stable", "TTT FFF NNN"),
        ("excluded-middle", "(amber OR blue) OR NOT blue", 3, "changes", "TTN TTT TTN"),
        ("always-true", "(amber OR blue) OR TRUE", 3, "stable", "TTT TTT TTT"),
        ("call-left", "mix(amber) OR blue", 1, "unknown", None),
    ],
}
_VALUES = {"F": False, "T": True, "N": None}


def cases() -> list[dict]:
    result = []
    for ext, (language, template) in _FORMS.items():
        prefix, suffix = template.split("@")
        start = len(prefix.encode())
        bank = _SQL if ext == "sql" else _BINARY
        for split, rows in bank.items():
            for number, (family, expr, mask, expected, table) in enumerate(rows, 1):
                if ext == "py":
                    expr = expr.replace("&&", "and").replace("||", "or").replace("!", "not ")
                key = f"{split}-{ext}-{number}"
                result.append({
                    "id": key, "file": f"{key}.{ext}", "language": language,
                    "source": prefix + expr + suffix,
                    "start": start, "end": start + len(expr.encode()),
                    "mask": mask, "split": split, "family": family, "expected": expected,
                    "outcomes": None if table is None else [_VALUES[c] for c in table if c != " "],
                })
    return result
