"""Explicit grammar registry. No loading modules named by input records."""
from __future__ import annotations

from functools import lru_cache
from importlib import import_module
from pathlib import PurePath

from tree_sitter import Language, Node

from .model import Value
from .snapshot import Paths


_SUFFIXES = {
    "java": ("java",),
    "javascript": ("js", "jsx", "mjs", "cjs"),
    "typescript": ("ts", "cts", "mts"),
    "tsx": ("tsx",),
    "arkts": ("ets", "arkts"),
    "python": ("py", "pyi", "py3"),
    "go": ("go",),
    "c": ("c",),
    "cpp": ("cpp", "hpp", "cc", "cxx", "hh", "hxx", "c++"),
    "rust": ("rs",),
    "sql": ("sql", "sqlite.sql"),
}
LANGUAGES = tuple(_SUFFIXES)
_SUFFIX = {ext: lang for lang, exts in _SUFFIXES.items() for ext in exts}
_ALIASES = {**_SUFFIX, **{lang: lang for lang in LANGUAGES}, "sqlite": "sql", "golang": "go"}
_ADAPTERS = {
    "javascript": "ecma", "typescript": "ecma", "tsx": "ecma", "arkts": "ecma",
    "go": "native", "rust": "native", "c": "native", "cpp": "native",
    "python": "pyflow", "sql": "sql",
}


def canonical(label: str) -> str:
    name = _ALIASES.get(label.lower()) if isinstance(label, str) else None
    if name is None:
        raise ValueError("unsupported language (choose from " + ", ".join(LANGUAGES) + ")")
    return name


def detect(file: str) -> str:
    suffix = PurePath(file).suffix
    if not suffix:  # Preserve v0.1 API calls using symbolic in-memory Java names.
        return "java"
    if suffix == ".C":
        return "cpp"
    if suffix.lower() == ".h":
        raise ValueError("ambiguous .h file: specify c or cpp")
    if lang := _SUFFIX.get(suffix[1:].lower()):
        return lang
    raise ValueError("unsupported file extension")


@lru_cache(maxsize=len(LANGUAGES))
def grammar(language: str) -> Language:
    if language not in LANGUAGES:
        raise ValueError("unsupported language")
    if language in {"typescript", "tsx"}:
        ts = import_module("tree_sitter_typescript")
        return Language(ts.language_tsx() if language == "tsx" else ts.language_typescript())
    return Language(import_module("tree_sitter_" + language).language())


def quoted_includes(root: Node):
    """Walk includes in the file and in header guards, not in function bodies."""
    stack = root.named_children
    while stack:
        item = stack.pop()
        if item.type in {"preproc_ifdef", "preproc_if", "preproc_else", "preproc_elif"}:
            stack.extend(item.named_children)
        elif item.type == "preproc_include":
            path = item.child_by_field_name("path")
            if path is not None and path.type == "string_literal":
                name = path.text[1:-1].decode("utf-8")
                if "\\" not in name:
                    yield name


def header_languages(roots, languages, headers, load):
    """Infer .h only through explicit quoted includes, following transitive edges."""
    paths = Paths(headers)
    pending = [(f, languages[f]) for f in roots if languages[f] in {"c", "cpp"}]
    found = {}
    while pending:
        file, lang = pending.pop()
        if file not in roots:
            continue
        for path in quoted_includes(roots[file]):
            key = paths.relative(file, path)
            if key is None or lang in found.get(key, ()):
                continue
            if key not in found:
                load(key, lang)
            found.setdefault(key, set()).add(lang)
            pending.append((key, lang))
    return {f for f, langs in found.items() if len(langs) > 1}


class Project:
    """Cache one lazy index per language family in the current snapshot."""

    def __init__(self, roots: dict[str, Node], languages: dict[str, str]):
        self._roots = roots
        self._languages = languages
        self._groups = {}
        self._indexes = {}
        for file, lang in languages.items():
            if lang != "java":
                self._groups.setdefault(self._group(lang), {})[file] = lang

    @staticmethod
    def _group(language: str) -> str:
        # TS/JS family modules can reference each other. Other grammars,
        # including C and C++, keep separate name-resolution environments.
        return "ecma" if _ADAPTERS[language] == "ecma" else language

    def evaluate(self, file: str, targets: list[Node]) -> dict[Node, Value]:
        language = self._languages[file]
        group = self._group(language)
        if group not in self._indexes:
            adapter = import_module("." + _ADAPTERS[language], __package__)
            langs = self._groups[group]
            files = {f: self._roots[f] for f in langs if f in self._roots}
            self._indexes[group] = adapter.Index(files, langs)
        return self._indexes[group].evaluate(file, targets)
