"""Compare literal conditions with added boolean facts on fixed teaching examples.

The only inputs are the generated functions and SELECTs below. The same ast-grep
branches feed both decisions. This trial measures neither existing rule packs nor
performance on applications.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from jstring import Inspector, __version__
from jstring.languages import LANGUAGES

from .experiment import _span
from .grammars import arguments


SHAPES = ("direct", "local", "copy", "overwrite")
LABELS = ("true", "false", "unknown")
_KIND = {"rust": "if_expression", "sql": "where"}
_HEADERS = {
    "java": ("int choose{}(boolean input)", "boolean "),
    "javascript": ("function choose{}(input)", "let "),
    "typescript": ("function choose{}(input: boolean): number", "let "),
    "tsx": ("function choose{}(input: boolean): number", "let "),
    "arkts": ("function choose{}(input: boolean): number", "let "),
    "c": ("int choose{}(bool input)", "bool "),  # C23
    "cpp": ("int choose{}(bool input)", "bool "),
    "rust": ("fn choose{}(input: bool) -> i32", "let "),
    "go": ("func choose{}(input bool) int", "var "),
    "python": ("def choose{}(input)", ""),
}


def _tokens(language):
    if language == "python":
        return ("True", "False", "input")
    if language == "sql":
        return ("TRUE", "FALSE", "$1")
    return ("true", "false", "input")


def _example(language, number, shape, token, old):
    """Mark exactly one condition. SQL replaces a column in a new projection."""
    condition = token if shape == "direct" else "flag"
    if language == "sql":
        relation = {
            "direct": "(SELECT 1 AS n) AS seed",
            "local": f"(SELECT {token} AS flag) AS seed",
            "copy": f"(SELECT first_flag AS flag FROM (SELECT {token} AS first_flag) AS seed) AS stage",
            "overwrite": f"(SELECT {token} AS flag FROM (SELECT {old} AS flag) AS seed) AS stage",
        }[shape]
        return f"SELECT 1 FROM {relation} WHERE «{condition}»;\n"

    header, declare = _HEADERS[language]
    mutable = "let mut " if language == "rust" else declare
    assignments = {
        "direct": [],
        "local": [f"{declare}flag = {token}"],
        "copy": [f"{declare}first = {token}", f"{declare}flag = first"],
        "overwrite": [f"{mutable}flag = {old}", f"flag = {token}"],
    }[shape]
    head = header.format(number)
    if language == "python":
        prefix = "".join(f"    {line}\n" for line in assignments)
        return f"{head}:\n{prefix}    if «{condition}»:\n        return 1\n    return 0\n"
    prefix = "".join(f"    {line};\n" for line in assignments)
    test = f"«{condition}»" if language in {"rust", "go"} else f"(«{condition}»)"
    end = "" if language == "go" else ";"
    return f"{head} {{\n{prefix}    if {test} {{ return 1{end} }}\n    return 0{end}\n}}\n"


def _corpus(language):
    comment = {"sql": "--", "python": "#"}.get(language, "//")
    opening = {"java": "class Trial {\n", "go": "package trial\n"}.get(language, "")
    source = bytearray(f"{comment} 布尔条件\n{opening}".encode())
    labels = {}
    yes, no, param = _tokens(language)
    for shape in SHAPES:
        for label, token in zip(LABELS, (yes, no, param), strict=True):
            old = no if token == yes else yes
            marked = _example(language, len(labels), shape, token, old)
            before, tail = marked.split("«")
            expr, after = tail.split("»")
            source.extend(before.encode())
            start = len(source)
            source.extend(expr.encode())
            labels[start, len(source)] = (shape, label)
            source.extend(after.encode())
    if language == "java":
        source.extend(b"}\n")
    return bytes(source), labels


def _scan(exe, language, source):
    with TemporaryDirectory() as tmp:
        cmd = [exe, "run", "--stdin", "--lang", language, "--json=stream",
               "--kind", _KIND.get(language, "if_statement"), *arguments(language, Path(tmp))]
        result = subprocess.run(cmd, input=source, cwd=tmp, capture_output=True, timeout=30)
    if result.returncode:
        raise ValueError(f"ast-grep {language} scan failed: " + result.stderr.decode(errors="replace"))
    return result.stdout


def _conditions(inspector, language, source, stream):
    """Align full branch spans first. Strip just the required condition wrapper."""
    root = inspector.evaluator.root_of("Trial")
    if root is None or root.has_error:
        raise ValueError(f"invalid {language} fixture")
    spans = set()
    for line in stream.splitlines():
        row = json.loads(line)
        try:
            if row["file"] != "STDIN" or row["language"].lower() != language:
                raise ValueError("unexpected ast-grep input or language")
            node = inspector.evaluator.exact_node("Trial", *_span(row, source))
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError("malformed ast-grep record") from exc
        if node is None or node.type != _KIND.get(language, "if_statement"):
            raise ValueError(f"unmatched {language} branch")
        test = node.child_by_field_name("predicate" if language == "sql" else "condition")
        if test and test.type in {"parenthesized_expression", "condition_clause"}:
            test = test.named_child(0) if test.named_child_count == 1 else None
        if test is None or test.byte_range in spans:
            raise ValueError(f"missing or duplicate {language} condition")
        spans.add(test.byte_range)
    return sorted(spans)


def _boolean(fact):
    value = fact.get("value")
    if fact.get("complete") is True and fact.get("kind") == "boolean" and type(value) is bool:
        return "true" if value else "false"
    return "unknown"


def _decide(literal, facts):
    state, value = (_boolean(facts[key]) for key in ("state", "value"))
    known = {state, value} - {"unknown"}
    combined = literal
    if literal == "unknown" and len(known) == 1:
        combined = known.pop()
    return dict(syntax=literal, state=state, value=value, combined=combined)


def _predict(language, source, stream):
    inspector = Inspector({"Trial": source}, languages={"Trial": language})
    spans = _conditions(inspector, language, source, stream)
    answers = inspector.at_many("Trial", spans, facts="state,value")
    yes, no, _ = _tokens(language)
    literals = {yes.encode(): "true", no.encode(): "false"}
    results = {}
    for (start, end), answer in zip(spans, answers, strict=True):
        if answer.get("byteOffset") != {"start": start, "end": end}:
            raise ValueError(f"unmatched {language} inspection range")
        literal = literals.get(source[start:end], "unknown")
        results[start, end] = _decide(literal, answer["facts"])
    return results


def _grade(predictions, labels):
    if predictions.keys() != labels.keys():
        raise ValueError("condition spans differ from the full annotated inventory")
    return [dict(start=start, end=end, shape=shape, expected=expected, **predictions[start, end])
            for (start, end), (shape, expected) in labels.items()]


def _summary(rows):
    totals = {}
    for label in (*LABELS, "total"):
        group = [r for r in rows if label == "total" or r["expected"] == label]
        syntax = [r["syntax"] != "unknown" and r["syntax"] == r["expected"] for r in group]
        combined = [r["combined"] != "unknown" and r["combined"] == r["expected"] for r in group]
        unresolved = sum(r["combined"] == "unknown" for r in group)
        totals[label] = dict(sites=len(group), syntax=sum(syntax), combined=sum(combined),
                             added=sum(b and not a for a, b in zip(syntax, combined)),
                             wrong=len(group) - sum(combined) - unresolved, unresolved=unresolved,
                             regressions=sum(a and not b for a, b in zip(syntax, combined)))
    return totals


def run(executable):
    found = shutil.which(executable)
    if not found:
        raise ValueError("ast-grep executable not found")
    exe = str(Path(found).resolve())
    version = subprocess.run([exe, "--version"], capture_output=True, check=True,
                             text=True, timeout=15).stdout.strip()
    if version != "ast-grep 0.51.4":
        raise ValueError("use ast-grep 0.51.4 for the branch trial")
    hashes, decisions = {}, {}
    for language in LANGUAGES:
        source, labels = _corpus(language)
        hashes[language] = sha256(source).hexdigest()
        predictions = _predict(language, source, _scan(exe, language, source))
        decisions[language] = _grade(predictions, labels)
    return {
        "schema": 1, "task": "Synthetic boolean conditions only. Literal baseline plus exact boolean facts.",
        "cwe": {"true": 571, "false": 570},
        "engine": {"astGrep": version, "sourceFlow": __version__, "facts": "state,value"},
        "sourceSha256": hashes, "decisions": decisions,
        "byLanguage": {lang: _summary(rows) for lang, rows in decisions.items()},
        "overall": _summary([r for rows in decisions.values() for r in rows]),
    }


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--ast-grep", default=os.getenv("AST_GREP", "ast-grep"))
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args(argv)
    try:
        report = run(args.ast_grep)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes((json.dumps(report, indent=2, sort_keys=True) + "\n").encode())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        cli.error(str(exc))
    print(json.dumps(report["overall"], sort_keys=True))


if __name__ == "__main__":
    main()
