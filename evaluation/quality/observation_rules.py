"""New neutral node selectors for the language facts experiment.

The legacy classroom rule library and #111 protocol remain frozen. Each
language gets a single pack, independent of test group, labels and values.
"""
from evaluation.cwe.syntax_checks import _MARKER, _SUFFIX

LANGUAGE = {ext: language for language, (ext, _) in _SUFFIX.items() if language != "sql"}


def selectors(language):
    kinds = {"binary": ["binary_operator" if language == "Python" else "binary_expression"]}
    if language in {"Java", "Python", "JavaScript", "Go", "Rust", "TypeScript"}:
        kinds["call"] = [{"Java": "method_invocation", "Python": "call"}.get(language, "call_expression")]
        kinds["branch"] = ["if_expression" if language == "Rust" else "if_statement"]
    if language in {"Java", "Python"}:
        kinds["loop"] = ["while_statement", "for_statement"]
    return kinds


def _rule(language, family, expr):
    return (f"id: observe-{family}-{_SUFFIX[language][0]}\nlanguage: {language}\nseverity: info\n"
            "message: Source observation for a language exercise.\nrule:\n" + expr)


def rules(language):
    arms = []
    for key, kinds in selectors(language).items():
        expr = ("  kind: " + kinds[0] if len(kinds) == 1
                else "  any:\n" + "\n".join(f"    - kind: {name}" for name in kinds))
        arms.append(_rule(language, key, expr))
    return ("\n---\n".join(arms) + "\n").encode()


def pack(language):
    marker = _rule(language, "transport", f"  kind: identifier\n  regex: '^{_MARKER}$'")
    return rules(language) + b"---\n" + marker.encode() + b"\n"
