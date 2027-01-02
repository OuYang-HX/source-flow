"""Direct integer helper names within one explicitly supplied Go package."""
import re

from . import handle_syntax
from .go_scope import directory, package_of
from .model import children
from .range_program import limit, need


_BUILD = re.compile(rb"//[ \t]*(?:go:build|\+build)\b")
# No build target or test configuration is part of the integer contract.
_CONDITIONAL = re.compile(
    r"_(?:test|aix|android|darwin|dragonfly|freebsd|hurd|illumos|ios|js|linux|netbsd|"
    r"openbsd|plan9|solaris|wasip1|windows|386|amd64|arm|arm64|loong64|mips|mipsle|"
    r"mips64|mips64le|ppc64|ppc64le|riscv64|s390x|wasm)\.go$"
)


class Book:
    builder_import = False

    def __init__(self, ev, file, owner):
        self._files = {}
        self._functions = {}
        folder = directory(file)
        files = ev.files()
        limit(len(files) <= 4096)
        package = None
        seen, imports = set(), set()
        nodes, size = 0, 0
        for path in files:
            if directory(path) != folder or ev.language_of(path) != "go":
                continue
            root = ev.root_of(path)
            need(root is not None and not root.has_error, "incomplete Go package")
            nodes += root.descendant_count
            size += root.end_byte
            limit(nodes <= 32768 and size <= 1048576 and len(path) <= 1024)
            basename = path.replace("\\", "/").rsplit("/", 1)[-1]
            need(basename not in seen, "duplicate Go source path")
            seen.add(basename)
            need(not basename.startswith((".", "_")) and not _CONDITIONAL.search(basename)
                 and not _BUILD.search(root.text), "conditional Go package")
            rows = children(root)
            name = package_of(rows)
            need(name and (package is None or name == package), "ambiguous Go package")
            package = name
            entries = rows[1:]
            if self.builder_import and entries and entries[0].type=="import_declaration":
                from .go_builders import imported_name
                imports.add(imported_name(entries[0]))
                entries = entries[1:]
            for fn in entries:
                need(fn.type == "function_declaration" and fn.child_by_field_name("body")
                     and not fn.child_by_field_name("type_parameters"), "expected ordinary Go functions")
                ident = fn.child_by_field_name("name")
                need(ident and ident.type == "identifier", "missing Go function name")
                key = ident.text
                need(key not in (b"_", b"init", b"int") and key not in self._functions,
                     "ambiguous Go function declaration")
                self._functions[key] = fn
                self._files[fn] = path
        need(not imports.intersection(self._functions), "Go import and declaration share a name")
        need(self.file_of(owner) == file, "unexpected Go entry file")

    def declares(self, fn, name):
        return name in self._functions

    def file_of(self, fn):
        need(fn in self._files, "function outside the supplied Go package")
        return self._files[fn]

    def resolve(self, owner, node, ids):
        need(owner in self._files, "unknown Go caller")
        name, args = handle_syntax.call(node, "go")
        need(name not in ids and name in self._functions, "shadowed or missing Go helper")
        return self._functions[name], name, args


class BuilderBook(Book):
    """Additionally admit the verified standard strings import for local builders."""
    builder_import = True
