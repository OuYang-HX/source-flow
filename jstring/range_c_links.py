"""Direct integer links within a snapshot of sibling C or C++ units."""
import re

from .handle_syntax import call
from .model import children
from .name_checks import _name
from .predicates import parts
from .range_program import limit, need
from .snapshot import Paths


_INCLUDE = re.compile(rb'#[ \t]*include[ \t]*"([A-Za-z0-9_-]+\.(?:h|hpp))"[ \t]*\r?\n')


def _signature(row):
    definition = row.type == "function_definition"
    need(definition or row.type == "declaration", "expected a function or prototype")
    items = parts(row)
    internal = bool(items and items[0].type == "storage_class_specifier"
                    and items[0].text == b"static")
    if internal:
        items = items[1:]
    need(len(items) == 3 and items[0].type == "primitive_type"
         and items[0].text in (b"int", b"void") and items[1].type == "function_declarator"
         and items[2].type == ("compound_statement" if definition else ";"),
         "expected a plain integer function signature")
    head = parts(items[1])
    need(len(head) == 2 and head[1].type == "parameter_list")
    name = _name(head[0])
    params = children(head[1])
    limit(len(params) <= 8)
    tokens = parts(head[1])
    empty = (len(tokens) == 2 and not params or
             len(tokens) == 3 and len(params) == 1 and params[0].text == b"void")
    if definition and items[0].text == b"void" and empty:
        return name, internal, (b"void", 0)
    need(params and len(tokens) == 2 * len(params) + 1 and tokens[0].type == "("
         and tokens[-1].type == ")" and tokens[1:-1:2] == params
         and all(t.type == "," for t in tokens[2:-1:2]), "expected fixed integer arity")
    names = set()
    for param in params:
        fields = parts(param)
        need(param.type == "parameter_declaration" and len(fields) in (1, 2)
             and fields[0].type == "primitive_type" and fields[0].text == b"int"
             and (not definition or len(fields) == 2), "expected integer parameters")
        if len(fields) == 2:
            ident = _name(fields[1])
            need(ident not in names, "duplicate integer parameter")
            names.add(ident)
    return name, internal, (items[0].text, len(params))


class Book:
    """Check agreement across units separately from visibility at each call."""

    signature = staticmethod(_signature)

    def __init__(self, ev, file, owner):
        self.lang = ev.language_of(file)
        need(self.lang in ("c", "cpp"))
        files = ev.files()
        limit(len(files) <= 4096 and sum(map(len, files)) <= 1048576)
        paths = Paths(files)
        self.owners = {}
        self.bodies = {}
        self.types = {}
        self.visible = {}
        self.nodes = self.size = 0
        suffix = "." + self.lang
        for unit in paths.siblings(file):
            if ev.language_of(unit) != self.lang and not unit.endswith(suffix):
                continue
            if unit.endswith((".h", ".hpp")):
                continue
            need(unit.endswith(suffix) and paths.relative(unit, unit.rsplit("/", 1)[-1]) == unit,
                 "ambiguous source unit")
            self.visible[unit] = {}
            root = self._root(ev, unit)
            rows = parts(root)
            data = root.text
            need(data.count(b"#") == sum(s.type == "preproc_include" for s in rows),
                 "unsupported preprocessing")
            for row in rows:
                if row.type != "preproc_include":
                    self._register(unit, row, row.start_byte)
                    continue
                match = _INCLUDE.fullmatch(row.text)
                start = row.start_byte - root.start_byte
                prefix = data[data.rfind(b"\n", 0, start) + 1:start]
                need(match and not prefix.strip(b" \t"), "expected a direct quoted header")
                header = paths.relative(unit, match[1].decode("ascii"))
                need(header is not None, "missing or ambiguous header")
                declarations = self._root(ev, header)
                need(b"#" not in declarations.text, "expected a declaration-only header")
                for decl in parts(declarations):
                    need(decl.type == "declaration", "expected a declaration-only header")
                    self._register(unit, decl, row.start_byte)
        need(self.file_of(owner) == file)

    def _root(self, ev, file):
        root = ev.root_of(file)
        need(ev.language_of(file) == self.lang and root and root.type == "translation_unit"
             and not root.has_error, "incomplete integer translation unit")
        self.nodes += root.descendant_count
        self.size += root.end_byte
        limit(self.nodes <= 32768 and self.size <= 1048576 and len(file) <= 1024)
        data = root.text
        need(not any(t in data for t in (b"??", b"%:", b"\\", b"\0")),
             "uncertain preprocessing")
        return root

    def _register(self, unit, row, offset):
        name, internal, signature = self.signature(row)
        key = (unit if internal else None, name)
        visible = self.visible[unit]
        previous, _ = visible.setdefault(name, (key, offset))
        need(previous == key and self.types.setdefault(key, signature) == signature,
             "conflicting function linkage or signature")
        if row.type == "function_definition":
            need(key not in self.bodies, "multiple integer helper definitions")
            self.bodies[key] = row
            self.owners[row] = unit

    def file_of(self, fn):
        need(fn in self.owners, "unknown integer function")
        return self.owners[fn]

    def resolve(self, owner, node, ids, *, procedure=False):
        name, args = call(node, self.lang)
        scope = self.visible[self.file_of(owner)]
        need(name in scope and name not in ids, "missing or shadowed helper declaration")
        key, offset = scope[name]
        need(offset < node.start_byte and key in self.bodies
             and self.types[key] == (b"void" if procedure else b"int", len(args)),
             "no visible matching integer declaration")
        return self.bodies[key], name, args
