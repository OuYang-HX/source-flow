"""Select simple parameter identifiers by syntax, without executing the input."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from evaluation.cwe.grammars import arguments


# Paths start at the identifier's immediate parent and proceed outwards.
_JS = ("formal_parameters", "function_declaration", "program")
_TS = [("required_parameter:pattern", *_JS), ("optional_parameter:pattern", *_JS)]
_C = ("parameter_list", "function_declarator", "function_definition", "translation_unit")
_C_PATHS = [("parameter_declaration:declarator", *_C),
            ("pointer_declarator:declarator", "parameter_declaration:declarator", *_C)]
_PY = ("parameters", "function_definition", "module")
_PATHS = {
    "java": ("java", [("formal_parameter:name", "formal_parameters", "method_declaration")]),
    "javascript": ("js", [_JS, ("assignment_pattern:left", *_JS)]),
    "typescript": ("ts", _TS),
    "tsx": ("tsx", _TS),
    "arkts": ("ets", _TS),
    "python": ("py", [_PY, ("typed_parameter", *_PY), ("default_parameter:name", *_PY),
                      ("typed_default_parameter:name", *_PY)]),
    "go": ("go", [("parameter_declaration:name", "parameter_list",
                   "function_declaration", "source_file")]),
    "c": ("c", _C_PATHS),
    "cpp": ("cpp", _C_PATHS + [("reference_declarator", "parameter_declaration", *_C)]),
    "rust": ("rs", [("parameter:pattern", "parameters", "function_item", "source_file")]),
}
_ALIASES = {"js": "javascript", "ts": "typescript", "c++": "cpp"}


def _branch(path):
    node = {}
    for step in reversed(path):
        kind, _, field = step.partition(":")
        parent = {"kind": kind, "stopBy": "neighbor", **node}
        if field:
            parent["field"] = field
        node = {"inside": parent}
    return node


def locate(binary, language, sources):
    """Map each original label to sorted unique UTF-8 byte spans [start, end)."""
    language = language.lower()
    language = _ALIASES.get(language, language)
    extension, paths = _PATHS[language]
    hits = {name: set() for name in sources}
    if not hits:
        return {}
    rule = {"id": "drawing-parameters", "language": language,
            "rule": {"kind": "identifier", "any": [_branch(p) for p in paths]}}
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        config = arguments(language, root)
        if not config:
            spec = root / "sgconfig.yml"
            spec.write_bytes(b"ruleDirs: []\n")
            config = ["--config", str(spec)]
        labels = {}
        for index, (label, source) in enumerate(sources.items()):
            filename = f"unit{index}.{extension}"
            labels[filename] = label
            (root / filename).write_bytes(source.encode("utf-8") if isinstance(source, str) else source)
        cmd = [str(binary), "scan", *config, "--inline-rules", json.dumps(rule),
               "--json=compact", *labels]
        result = subprocess.run(cmd, cwd=root, check=True, capture_output=True, timeout=30)
        for match in json.loads(result.stdout):
            label = labels[Path(match["file"]).name]
            span = match["range"]["byteOffset"]
            hits[label].add((span["start"], span["end"]))
    return {name: [{"start": a, "end": b} for a, b in sorted(spans)]
            for name, spans in hits.items()}
