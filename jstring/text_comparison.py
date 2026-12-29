"""Compare bounded portions of two known titles on one explicit snapshot.

The source may intentionally select a prefix, suffix or slice. A separate
caller-supplied contract is required to compare that predicate with equality
of the two originals under the same case policy.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re
from unicodedata import category, normalize

from tree_sitter import Node

from .direct_calls import Unresolved, _require
from .model import children
from .predicates import parts
from .structure import enclosing, position
from .units_of_text import _BYTES, _SCALARS, _UTF16, _encoding, _text


@dataclass(frozen=True, slots=True)
class FullTextContract:
    """An expectation attached to this exact boolean expression."""
    file: str
    node: Node


_UNITS = {"python": _SCALARS, "java": _UTF16, "go": _BYTES}
_EQUALITY = {"python": "comparison_operator", "go": "binary_expression"}
_KINDS = {"python": "string", "java": "string_literal", "go": "interpreted_string_literal"}
_CASE_METHODS = {b"lower", b"upper", b"casefold"}


def _unknown(node, reason):
    return dict(kind="text-comparison", complete=False, status="unknown", reasons=[reason],
                operation=None, unit=None, left=None, right=None, match=None, fullEqual=None,
                exactEqual=None, comparison=None, coverage=None, caseMode=None, assumptions=[],
                **(position(node) if isinstance(node, Node) else {}))


def _field(node, key):
    child = node.child_by_field_name(key)
    _require(child, "missing syntax field")
    return child


def _one(node):
    args = children(node)
    _require(len(args) == 1, "expected one expression")
    return args[0]


def _units(text, lang):
    encoded = text.encode("utf-8")
    if lang == "go":
        return tuple(encoded)
    if lang == "python":
        return tuple(map(ord, text))
    raw = text.encode("utf-16-le")
    return tuple(raw[i] + 256 * raw[i + 1] for i in range(0, len(raw), 2))


@dataclass(frozen=True, slots=True)
class _Piece:
    """Keep the original units even when the chosen part splits a character."""
    origin: Node
    units: tuple[int, ...]
    start: int
    end: int
    scalars: int
    transform: bytes | None = None

    @property
    def size(self):
        return self.end - self.start

    @property
    def full(self):
        return self.start == 0 and self.end == len(self.units)

    def cut(self, start, end):
        _require(0 <= start <= end <= self.size, "unproven text bounds")
        return replace(self, start=self.start + start, end=self.start + end)

    def evidence(self, file, operand):
        return dict(file=file, **position(operand), length=len(self.units), start=self.start,
                    end=self.end, source=dict(file=file, **position(self.origin)))


def _method(node, lang):
    if lang == "java":
        _require(node.type == "method_invocation" and not node.child_by_field_name("type_arguments"),
                 "expected a Java String operation")
        receiver, name = _field(node, "object"), _field(node, "name")
    else:
        _require(lang == "python" and node.type == "call", "expected a Python str operation")
        access = _field(node, "function")
        _require(access.type == "attribute", "expected an ordinary text method")
        receiver, name = _field(access, "object"), _field(access, "attribute")
    _require(name.end_byte - name.start_byte <= 64, "method name limit")
    return receiver, name.text, children(_field(node, "arguments"))


class _Analysis:
    def __init__(self, flow, file, node, unit):
        self.flow, self.file, self.unit = flow, file, unit
        ev = flow.ev
        self.lang = ev.language_of(file)
        _require(self.lang in _UNITS and isinstance(node, Node) and unit and self.lang == unit.lang
                 and ev.exact_node(file, *node.byte_range) == node and enclosing(node) == unit.node,
                 "expected an in-snapshot text comparison")
        self.root = root = ev.root_of(file)
        _require(root and not root.has_error and root.end_byte <= 131072 and root.descendant_count <= 4096
                 and node.end_byte - node.start_byte <= 4096 and node.descendant_count <= 256,
                 "unsupported source or comparison size")
        if self.lang == "python":
            _require(_encoding(flow, root), "unsupported source encoding")
        if self.lang == "java":
            _require(b"\\u" not in root.text, "Java early Unicode translation")
        self.remaining = 192
        self.bindings_checked = False

    def visit(self, node, depth):
        self.remaining -= 1
        _require(self.remaining >= 0 and depth <= 16 and node.child_count <= 64
                 and node.end_byte - node.start_byte <= 4096, "text comparison budget exceeded")

    def initial(self, node):
        scope = self.unit.node
        _require(scope.type in {"function_definition", "method_declaration", "function_declaration",
                                "constructor_declaration"}, "expected a local binding")
        if not self.bindings_checked:
            if self.lang == "java":
                _require(not any(category(c) in {"Cf", "Cc"} and c not in "\r\n\t\f"
                                 for c in scope.text.decode()), "uncertain Java identifier spelling")
            self.bindings_checked = True
        if self.lang == "python":
            key = normalize("NFKC", node.text.decode())
            parent = scope.parent
            while parent:
                if parent.type == "class_definition":
                    stem = normalize("NFKC", _field(parent, "name").text.decode()).lstrip("_")
                    _require(not key.startswith(("__", "_" + stem + "__")), "possible private-name alias")
                    break
                parent = parent.parent
        initial = self.unit.bindings.initializer(node)
        _require(initial and initial.end_byte <= node.start_byte, "no stable local initializer")
        return initial

    def index(self, node, depth):
        self.visit(node, depth)
        lang = self.lang
        if node.type == "identifier":
            value = self.initial(node)
            if lang == "go":
                # Inferred integer literals and len default to int. A narrow
                # named local, even through a copy, can wrap before indexing.
                decl = self.unit.bindings.declaration(node)
                _require(decl and decl.parent, "unknown Go index declaration")
                hint = decl.parent.child_by_field_name("type")
                if hint:
                    owner = self.unit.node
                    _require(hint.text == b"int" and owner.type == "function_declaration"
                             and not owner.child_by_field_name("type_parameters"),
                             "uncertain Go index width")
                    self.flow.resolver.types._go_builtin(self.file, "int")
            return self.index(value, depth + 1)
        if node.type == "parenthesized_expression":
            return self.index(_one(node), depth + 1)
        if node.type in {"integer", "int_literal", "decimal_integer_literal"}:
            _require(re.fullmatch(rb"0|[1-9][0-9]{0,5}", node.text), "unsupported text index literal")
            value = self.flow.constant(node, lang)
            _require(value.exact and value.kind == "integer", "uncertain text index")
            return value.values[0]
        if node.type in {"unary_operator", "unary_expression"}:
            items = parts(node)
            _require(len(items) == 2 and items[0].type in {"+", "-"}, "unsupported index sign")
            n = self.index(items[1], depth + 1)
            return -n if items[0].type == "-" else n
        if node.type in {"binary_operator", "binary_expression"}:
            items = parts(node)
            _require(len(items) == 3 and items[1].type in {"+", "-"}, "unsupported index operation")
            a, b = self.index(items[0], depth + 1), self.index(items[2], depth + 1)
            value = a + b if items[1].type == "+" else a - b
            _require(abs(value) <= 1000000, "index arithmetic limit")
            return value
        if lang == "java":
            base, method, args = _method(node, lang)
            _require(method == b"length" and not args, "expected Java string length")
        else:
            _require(node.type in {"call", "call_expression"} and _field(node, "function").text == b"len"
                     and self.flow.names.builtin(self.file, self.unit.node, "len"), "uncertain length binding")
            base = _one(_field(node, "arguments"))
        return self.piece(base, depth + 1).size

    def piece(self, node, depth=0):
        self.visit(node, depth)
        lang, kind = self.lang, node.type
        if kind == "parenthesized_expression":
            return self.piece(_one(node), depth + 1)
        if kind == "identifier":
            return self.piece(self.initial(node), depth + 1)
        if kind == _KINDS[lang]:
            text = _text(self.flow, self.file, node, lang)
            units = _units(text, lang)
            return _Piece(node, units, 0, len(units), len(text))
        if kind in {"binary_operator", "binary_expression"}:
            items = parts(node)
            _require(len(items) == 3 and items[1].type == "+", "expected text concatenation")
            a, b = self.piece(items[0], depth + 1), self.piece(items[2], depth + 1)
            _require(a.full and b.full and not a.transform and not b.transform,
                     "concatenation of transformed text")
            _require(a.scalars + b.scalars <= 256, "combined text limit")
            units = a.units + b.units
            return _Piece(node, units, 0, len(units), a.scalars + b.scalars)
        if lang == "go" and kind == "slice_expression":
            _require(not node.child_by_field_name("capacity") and sum(c.type == ":" for c in parts(node)) == 1,
                     "unsupported Go slice")
            value = self.piece(_field(node, "operand"), depth + 1)
            start, end = (node.child_by_field_name(k) for k in ("start", "end"))
            return value.cut(self.index(start, depth + 1) if start else 0,
                             self.index(end, depth + 1) if end else value.size)
        if lang == "python" and kind == "subscript":
            items = children(node)
            # Even one trailing comma forms a tuple subscript in Python.
            _require(len(items) == 2 and items[1].type == "slice" and len(parts(node)) == 4,
                     "expected a single text slice")
            value = self.piece(items[0], depth + 1)
            bounds = [None]
            for item in parts(items[1]):
                if item.type == ":":
                    bounds.append(None)
                else:
                    _require(bounds[-1] is None, "ambiguous slice")
                    bounds[-1] = self.index(item, depth + 1)
            _require(len(bounds) == 2 or len(bounds) == 3 and bounds[2] in {None, 1},
                     "unsupported slice stride")
            a, b, _ = slice(*bounds).indices(value.size)
            return value.cut(a, max(a, b))
        base, method, args = _method(node, lang)
        if lang == "python" and method in _CASE_METHODS and not args:
            value = self.piece(base, depth + 1)
            _require(not value.transform, "multiple case transformations")
            return replace(value, transform=method)
        _require(lang == "java" and method == b"substring" and len(args) in {1, 2},
                 "unsupported text transformation")
        value = self.piece(base, depth + 1)
        return value.cut(self.index(args[0], depth + 1),
                         self.index(args[1], depth + 1) if len(args) == 2 else value.size)

    def go_call(self, node):
        from .go_integers import _qualifier

        _require(node.type == "call_expression" and self.unit.node.type in {
            "function_declaration", "method_declaration"}, "expected a qualified Go strings call")
        callee = _field(node, "function")
        _require(callee.type == "selector_expression", "expected a Go package qualifier")
        base = _field(callee, "operand")
        _require(base.type == "identifier" and base.text != b"_" and len(base.text) <= 128,
                 "expected an import name")
        name = base.text.decode()
        imports = []
        pending = [n for n in children(self.root) if n.type == "import_declaration"]
        while pending:
            syntax = pending.pop()
            if syntax.type == "import_spec":
                if _qualifier(syntax) == name:
                    imports.append(_field(syntax, "path").text)
            else:
                pending.extend(children(syntax))
        _require(len(imports) == 1 and imports[0] in {b'"strings"', b"\x60strings\x60"},
                 "uncertain Go standard package")
        # Type parameters, including those declared on a generic receiver,
        # can turn a qualified-looking call into a method expression. They
        # are not ordinary value locals in the lexical binding table.
        for field in ("type_parameters", "receiver"):
            header = self.unit.node.child_by_field_name(field)
            pending = [header] if header else []
            while pending:
                part = pending.pop()
                if part.type in {"identifier", "type_identifier"}:
                    _require(part.text != base.text, "ambiguous Go receiver or type parameter")
                pending.extend(children(part))
        bindings = self.unit.bindings
        _require(not bindings.issues and bindings.declaration(base) is None and
                 all(local != name for _, local, _, _ in bindings.locals_in_order()),
                 "possibly shadowed Go package")
        args = children(_field(node, "arguments"))
        _require(len(args) == 2, "expected two string arguments")
        methods = {b"HasPrefix": "prefix", b"HasSuffix": "suffix", b"EqualFold": "equals"}
        method = _field(callee, "field").text
        _require(method in methods, "unsupported Go string operation")
        return methods[method], args[0], args[1], method == b"EqualFold", ()

    def operation(self, node):
        self.visit(node, 0)
        while node.type == "parenthesized_expression":
            node = _one(node)
            self.visit(node, 0)
        if node.type == _EQUALITY.get(self.lang):
            items = parts(node)
            _require(len(items) == 3 and items[1].text == b"==", "expected a single text equality")
            return "equals", items[0], items[2], False, ()
        if self.lang == "go":
            return self.go_call(node)
        base, method, args = _method(node, self.lang)
        if self.lang == "python":
            _require(method in {b"startswith", b"endswith"} and 1 <= len(args) <= 3,
                     "unsupported Python text operation")
            op = "prefix" if method == b"startswith" else "suffix"
            return op, base, args[0], False, args[1:]
        if method in {b"equals", b"equalsIgnoreCase"} and len(args) == 1:
            return "equals", base, args[0], method == b"equalsIgnoreCase", ()
        if method == b"startsWith" and len(args) in {1, 2}:
            return "prefix", base, args[0], False, args[1:]
        if method == b"endsWith" and len(args) == 1:
            return "suffix", base, args[0], False, ()
        _require(method == b"regionMatches" and len(args) in {4, 5},
                 "unsupported Java text operation")
        fold = False
        if len(args) == 5:
            _require(args[0].type in {"true", "false"}, "unknown case policy")
            fold, args = args[0].type == "true", args[1:]
        return "region", base, args[1], fold, (args[0], args[2], args[3])

    def compare(self, node, required):
        operation, a, b, fold, bounds = self.operation(node)
        left, right = self.piece(a), self.piece(b)
        _require(left.transform == right.transform, "inconsistent case transformations")
        fold = fold or left.transform is not None
        args = [self.index(bound, 0) for bound in bounds]
        if operation == "region":
            x, y, length = args
            left, right = left.cut(x, x + length), right.cut(y, y + length)
        if operation in {"prefix", "suffix"}:
            if args and self.lang == "python":
                # Python can reject an empty prefix beyond the actual end.
                # Do not reinterpret that case as an ordinary empty slice.
                _require(args[0] <= left.size, "prefix window outside text")
                lo, hi, _ = slice(args[0], args[1] if len(args) > 1 else None).indices(left.size)
                left = left.cut(lo, hi)
            elif args:
                left = left.cut(args[0], left.size)
            width = min(left.size, right.size)
            offset = left.size - width if operation == "suffix" else 0
            left = left.cut(offset, offset + width)
        x, y = left.units, right.units
        exact = x == y
        if fold:
            _require(all(c < 128 for c in x + y), "case mapping outside the ASCII profile")
            x, y = bytes(x).lower(), bytes(y).lower()
        match = x[left.start:left.end] == y[right.start:right.end]
        whole = x == y
        comparison = None
        if required:
            status = "agrees" if match == whole else ("partial-match" if match else "missed-whole")
            comparison = dict(requirement="full-text", status=status)
        assumptions = ["valid source in the supplied snapshot", "ordinary evaluation reaches the comparison"]
        if fold:
            assumptions.append("ASCII case policy")
        return dict(kind="text-comparison", complete=True, status="known", reasons=[], **position(node),
                    operation=operation, unit=_UNITS[self.lang], match=match, fullEqual=whole,
                    exactEqual=exact, caseMode="ascii-insensitive" if fold else "sensitive",
                    coverage="full" if left.full and right.full else "partial",
                    left=left.evidence(self.file, a), right=right.evidence(self.file, b),
                    assumptions=assumptions, comparison=comparison)


def describe(flow, file: str, node: Node, unit, *, contract: FullTextContract | None = None) -> dict:
    """Observe comparison scope. Only an exact optional contract requests a verdict."""
    try:
        _require(type(file) is str and len(file) <= 1024, "expected a snapshot file")
        if contract is not None:
            _require(isinstance(contract, FullTextContract) and type(contract.file) is str
                     and contract.file == file and isinstance(contract.node, Node) and contract.node == node,
                     "expected a full-text contract at this exact comparison")
        return _Analysis(flow, file, node, unit).compare(node, contract is not None)
    except Unresolved as exc:
        return _unknown(node, str(exc))
    except (ValueError, IndexError, OverflowError, RecursionError):
        return _unknown(node, "unsupported text comparison")
