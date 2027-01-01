"""Bounded links for direct integer helpers in sibling ES modules."""
import re

from .handle_syntax import call
from .languages import _SUFFIXES
from .model import children
from .name_checks import _ECMA, _name
from .predicates import parts
from .range_program import limit, need
from .snapshot import Paths


_EXTENSIONS = tuple("." + ext for lang in sorted(_ECMA) for ext in _SUFFIXES[lang])


def _only(node, kind):
    items = children(node)
    need(len(items) == 1 and items[0].type == kind, "expected one named import")
    return items[0]


def _binding(stmt):
    tokens = [t.type for t in parts(stmt)]
    if tokens and tokens[-1] == ";":
        tokens.pop()
    need(tokens == ["import", "import_clause", "from", "string"], "unsupported module import")
    clause, source = children(stmt)
    spec = _only(_only(clause, "named_imports"), "import_specifier")
    need([t.type for t in parts(spec)] in (["identifier"], ["identifier", "as", "identifier"]),
         "expected a named value import")
    name = _name(spec.child_by_field_name("name"))
    alias = spec.child_by_field_name("alias")
    raw = source.text
    need(len(raw) <= 256 and re.fullmatch(rb"\./[a-zA-Z0-9_-]+(?:\.[a-z]+)?", raw[1:-1]),
         "expected a sibling module")
    return _name(alias) if alias else name, name, raw[1:-1].decode("ascii")


class Book:
    """Index only modules reachable by static imports in this snapshot."""

    def __init__(self, ev, file, owner):
        self.lang = ev.language_of(file)
        need(self.lang in _ECMA)
        files = ev.files()
        limit(len(files) <= 1024 and sum(map(len, files)) <= 262144)
        self.paths = Paths(files)
        self.owners = {}
        self.scopes = {}
        self.ev = ev
        self._load(file, 0)
        need(self.file_of(owner) == file)

    def _load(self, file, depth):
        limit(depth <= 12)
        if file in self.scopes:
            need(self.scopes[file] is not None, "cyclic integer module import")
            return self.scopes[file][1]
        limit(len(self.scopes) < 32)
        self.scopes[file] = None
        root = self.ev.root_of(file)
        need(self.ev.language_of(file) == self.lang and root and not root.has_error,
             "missing or incompatible integer module")
        limit(root.end_byte <= 262144 and root.descendant_count <= 8192)
        scope, exports = {}, {}
        for stmt in children(root):
            if stmt.type == "import_statement":
                local, name, path = _binding(stmt)
                candidates = [path]
                if "." not in path[2:]:
                    candidates.extend(path + ext for ext in _EXTENSIONS)
                else:
                    need(path.endswith(_EXTENSIONS))
                target = self.paths.select(file, candidates)
                need(target is not None, "missing or ambiguous sibling module")
                fn = self._load(target, depth + 1).get(name)
                need(fn is not None, "missing named function export")
            else:
                exported = stmt.type == "export_statement"
                if exported:
                    need([t.type for t in parts(stmt)] == ["export", "function_declaration"],
                         "expected a direct function export")
                    fn = _only(stmt, "function_declaration")
                else:
                    need(stmt.type == "function_declaration", "unsupported module statement")
                    fn = stmt
                local = _name(fn.child_by_field_name("name"))
                self.owners[fn] = file
                if exported:
                    exports[local] = fn
                pending = [fn]
                while pending:
                    item = pending.pop()
                    need(item.type != "import", "dynamic module import")
                    pending.extend(children(item))
            need(local not in scope, "ambiguous module binding")
            scope[local] = fn
        self.scopes[file] = scope, exports
        return exports

    def file_of(self, fn):
        need(fn in self.owners, "unregistered integer function")
        return self.owners[fn]

    def resolve(self, owner, node, ids):
        name, args = call(node, self.lang)
        scope, _ = self.scopes[self.file_of(owner)]
        need(name in scope and name not in ids, "missing or shadowed integer function")
        # A later lexical declaration can hide an earlier call in the same block.
        pending = [owner]
        while pending:
            item = pending.pop()
            if item.type == "identifier" and item.text == name:
                need(item.parent == owner or (item.parent.type == "call_expression"
                     and item == item.parent.child_by_field_name("function")),
                     "uncertain local function binding")
            pending.extend(children(item))
        return scope[name], name, args
