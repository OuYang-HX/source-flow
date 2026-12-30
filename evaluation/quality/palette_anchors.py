"""Cross-check syntax positions for small standalone classroom snippets only."""
from collections import defaultdict
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from tree_sitter import Parser

from evaluation.cwe.grammars import _library
from jstring.languages import grammar


_LANG = {
    "java": ("Java", "java"), "javascript": ("JavaScript", "js"),
    "typescript": ("TypeScript", "ts"), "tsx": ("Tsx", "tsx"),
    "arkts": ("arkts", "ets"), "python": ("Python", "py"),
    "go": ("Go", "go"), "c": ("C", "c"), "cpp": ("Cpp", "cpp"),
    "sql": ("sql", "sql"),
    "rust": ("Rust", "rs"),
}


def _kind(language):
    return {
        "java": "array_access",
        "python": "subscript",
        "go": "index_expression",
        "rust": "index_expression",
        "sql": "select",
    }.get(language, "subscript_expression")


def render(language):
    """Exact rule bytes passed to scan."""
    if not isinstance(language, str) or language not in _LANG:
        raise ValueError("unknown language")
    return (f"id: palette-{language}\nlanguage: {_LANG[language][0]}\n"
            "severity: info\nmessage: Palette element or literal projection\n"
            f"rule:\n  kind: {_kind(language)}\n").encode()


def positions(cases):
    """Independent offline inventory of half-open UTF-8 ranges."""
    if type(cases) is not list or len(cases) > 4096:
        raise ValueError("expected a list of at most 4096 snippets")
    parsers = {}
    result = {}
    total = 0
    for case in cases:
        if (type(case) is not dict or case.keys() != {"id", "language", "source"}
                or any(type(x) is not str or not x.strip() or "\0" in x for x in case.values())):
            raise ValueError("expected nonempty id, language and source strings only")
        key, lang = case["id"], case["language"]
        data = case["source"].encode()
        total += len(data)
        if key in result or lang not in _LANG:
            raise ValueError("duplicate id or unsupported language")
        if len(data) > 65536 or total > 16 * 1024 * 1024:
            raise ValueError("classroom source limit exceeded")
        if lang not in parsers:
            parsers[lang] = Parser(grammar(lang))
        root = parsers[lang].parse(data).root_node
        if root.has_error:
            raise ValueError(f"invalid {lang} syntax")
        stack = [root]
        spans = []
        while stack:
            node = stack.pop()
            if node.type == _kind(lang):
                spans.append([node.start_byte, node.end_byte])
                if len(spans) > 128:
                    raise ValueError("too many anchors")
            stack.extend(node.named_children)
        result[key] = sorted(spans)
    return result


def _scan(language, files, binary, grammars):
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        folder = base / "classroom"
        folder.mkdir()
        for name, (_, data) in files.items():
            (folder / name).write_bytes(data)
        rule = base / "anchors.yml"
        rule.write_bytes(render(language))
        config = base / "sgconfig.yml"
        spec = "ruleDirs: []\n"
        extra = []
        if language in {"arkts", "sql"}:
            library = "grammar.node" if language == "arkts" else "grammar.so"
            (base / library).write_bytes(_library(language, grammars))
            spec += (f"customLanguages:\n  {language}:\n    libraryPath: ./{library}\n"
                     f"    languageSymbol: tree_sitter_{language}\n"
                     f"    extensions: [{_LANG[language][1]}]\n")
            if language == "sql":
                spec += "    expandoChar: _\n"
            extra = ["--custom-languages", "allow"]
        config.write_bytes(spec.encode())
        command = [str(Path(binary).resolve(strict=True)), "scan", "--config", str(config),
                   *extra, "--rule", str(rule), "--json=stream", "--threads", "1",
                   "--no-ignore", "global", "--no-ignore", "parent", "."]
        run = subprocess.run(command, cwd=folder, capture_output=True, timeout=90,
                             stdin=subprocess.DEVNULL)
        if run.returncode:
            raise RuntimeError(f"{language} scan failed: {run.stderr[:500].decode(errors='replace')}")
    return run.stdout


def _hits(language, files, output):
    hits = {key: [] for key, _ in files.values()}
    for line in output.splitlines():
        hit = json.loads(line)
        name = hit["file"].removeprefix("./").removeprefix(".\\")
        if (name not in files or hit["file"] not in {name, "./" + name, ".\\" + name}
                or hit["ruleId"] != "palette-" + language
                or hit["language"] != _LANG[language][0] or hit["severity"] != "info"):
            raise ValueError("unexpected anchor selector or path")
        key, data = files[name]
        offset = hit["range"]["byteOffset"]
        start, end = offset["start"], offset["end"]
        if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(data)
                or hit["text"].encode() != data[start:end]):
            raise ValueError("invalid anchor range")
        hits[key].append([start, end])
    return {key: sorted(rows) for key, rows in hits.items()}


def anchors(cases, binary, grammars):
    """Scan once per language using trusted CLI and pinned archive directory."""
    expected = positions(cases)
    groups = defaultdict(dict)
    for index, case in enumerate(cases):
        language = case["language"]
        name = f"Drawing{index:04d}.{_LANG[language][1]}"
        groups[language][name] = (case["id"], case["source"].encode())
    found = {}
    for language, files in groups.items():
        output = _scan(language, files, binary, grammars)
        found.update(_hits(language, files, output))
    if found != expected:
        raise ValueError("ast-grep and Tree-sitter anchor ranges disagree")
    return {key: found[key] for key in expected}
