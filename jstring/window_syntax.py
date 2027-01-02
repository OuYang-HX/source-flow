"""Lower text slicing and integer bounds without retaining caption contents."""
import re

from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import arguments
from .handle_guards import _unwrap
from .handle_syntax import call, identifier, module, procedure
from .model import children
from .name_checks import _ECMA
from .optional_syntax import _binding, _external
from .predicates import parts
from .ticket_returns import _one
from .units_of_text import _encoding


_UNITS = {"python":"unicode-scalars", "sql":"unicode-scalars", "java":"utf16-units",
          **dict.fromkeys(_ECMA, "utf16-units"),
          **dict.fromkeys(("go","rust","c","cpp"), "utf8-bytes")}
_TEXT = {"string", "string_literal", "interpreted_string_literal"}
_NUMBERS = {"decimal_integer_literal", "integer_literal", "integer", "int_literal", "number", "number_literal"}


def need(ok, why="expected a closed text window on ordinary local values"):
    if not ok:
        raise Unsupported(why)


def limit(ok):
    if not ok:
        raise Exhausted("text window limit exceeded")


def _literal(node, lang):
    raw = node.text
    limit(len(raw) <= 8192)
    need(len(raw) >= 2 and raw[0] == raw[-1] and b"\x00" not in raw and b"\n" not in raw and b"\r" not in raw)
    if lang == "sql":
        need(raw[0] == 39 and b"'" not in raw[1:-1].replace(b"''",b""))
        value = raw[1:-1].replace(b"''",b"'").decode()
    else:
        quotes = b"\"'" if lang in _ECMA | {"python"} else b'"'
        need(raw[0] in quotes and raw[:1] not in raw[1:-1] and b"\\" not in raw,
             "expected a plain unescaped scalar string")
        value = raw[1:-1].decode()
    limit(len(value) <= 4096)
    unit = _UNITS[lang]
    if unit == "utf8-bytes":
        return [len(ch.encode()) for ch in value]
    if unit == "utf16-units":
        return [1 + (ord(ch) > 65535) for ch in value]
    return [1] * len(value)


def _native(stmt, lang):
    fields = parts(stmt)
    need(fields[-1].type == ";" and fields[-2].type == "init_declarator")
    t, dec = fields[:-2], fields[-2]
    tokens = parts(dec)
    need(len(tokens) == 3 and tokens[1].type == "=")
    dest, value = tokens[0], tokens[2]
    if lang == "c" and [n.text for n in t] == [b"const", b"char"]:
        need(dest.type == "pointer_declarator" and len(parts(dest)) == 2 and parts(dest)[0].type == "*")
        return _one(dest), value, "text"
    need(len(t) == 1)
    if t[0].text == b"int":
        return dest, value, "number"
    need(lang == "cpp" and t[0].text == b"std::string")
    return dest, value, "text"


def _init(stmt, lang):
    if lang in {"c","cpp"} and stmt.type == "declaration":
        return (*_native(stmt, lang), "new")
    if lang == "rust" and stmt.type == "let_declaration":
        fields = parts(stmt)
        name = stmt.child_by_field_name("pattern")
        typ, value = stmt.child_by_field_name("type"), stmt.child_by_field_name("value")
        mutable = fields[1].type == "mutable_specifier"
        need(value and name and len(fields) == 5 + mutable + 2*bool(typ) and fields[-3].type == "=")
        need(not typ or typ.text in (b"&str",b"usize"))
        return name, value, ("text" if typ.text == b"&str" else "number") if typ else None, "new" if mutable else "fixed"
    if lang == "java" and stmt.type == "local_variable_declaration":
        fields = parts(stmt)
        fixed = fields[0].type == "modifiers"
        if fixed:
            need(fields[0].text == b"final")
            fields = fields[1:]
        need(len(fields) == 3 and fields[0].text in (b"String",b"int") and fields[1].type == "variable_declarator")
        dest, value = fields[1].child_by_field_name("name"), fields[1].child_by_field_name("value")
        need(dest and value and len(parts(fields[1])) == 3)
        return dest, value, "text" if fields[0].text == b"String" else "number", "fixed" if fixed else "new"
    name, value, mode = _binding(stmt, lang)
    declared = None
    if lang in _ECMA and stmt.type == "lexical_declaration":
        decl = _one(stmt)
        typ = decl.child_by_field_name("type")
        if typ:
            need(_one(typ).text in (b"string", b"number"))
            declared = "number" if _one(typ).text == b"number" else "text"
    return name, value, declared, mode


def _limits(items, op):
    keys = [i for i,t in enumerate(items) if t.type == op]
    need(len(keys) == 1 and len(items) <= 3 and keys[0] <= 1 and len(items)-keys[0] <= 2,
         "expected two slice endpoints without stride")
    return items[0] if keys[0] else None, items[-1] if keys[0]+1 < len(items) else None


class Window:
    def __init__(self, flow, file, node, unit, policy):
        self.file, self.lang, self.nodes, self.slots, self.fixed = file, unit.lang, [], {}, set()
        self.flow, self.links = flow, None
        self.prefix = policy.get("prefix")
        lang = self.lang
        need(lang in _UNITS and (lang == "sql") == ("dialect" in policy)
             and (lang == "c") == bool(self.prefix), "expected matching window language and contract")
        if lang == "sql":
            root = flow.ev.root_of(file)
            need(root and not root.has_error and node.type == "invocation" and len(children(root)) == 1)
            limit(root.descendant_count <= 4096 and root.end_byte <= 65536)
            self.scope = _at(file, root)
            self.root = self.expr(node)
            self.arguments = [self.root]
            return
        fn = unit.node
        if "helpers" in policy:
            from .scalar_links import Links
            self.links = Links(flow.ev, file, lang, fn, policy["helpers"])
            self.names = self.links.table or {}
        else:
            self.names = module(flow.ev, file, lang, fn)
        params, rows, _ = procedure(fn, lang, False)
        self.owner, self.stack = fn, (fn,)
        self.check_owner()
        self.scope = _at(file, fn)
        observer, args = call(node, lang)
        stmt, index = node.parent, policy["argument"]
        need(not params and stmt in rows and stmt.type == "expression_statement" and _one(stmt) == node
             and index < len(args) <= 8, "select a standalone drawing call and one text argument")
        _external(fn, {observer})
        need(not self.prefix or observer != self.prefix.encode())
        self.lower(rows[:rows.index(stmt)])
        # Avoid inferring through an effectful sibling argument.
        refs = [self.expr(a) for a in args]
        self.root, self.arguments = refs[index], refs

    def check_owner(self):
        if self.lang == "python":
            need(_encoding(self.flow, self.flow.ev.root_of(self.file)), "uncertain source encoding")
        if self.lang == "go" and self.links:
            self.links.check_markers(self.owner, {b"string", b"int"})
        if self.lang == "java":
            need(self.owner.parent.parent.child_by_field_name("name").text != b"String",
                 "shadowed string type")
        if self.prefix:
            need(self.prefix not in self.names)
            _external(self.owner, {self.prefix.encode()})
            if self.links:
                self.links.check_markers(self.owner, {self.prefix.encode()})

    def lower(self, rows):
        lang = self.lang
        for earlier in rows:
            dest, value, declared, mode = _init(earlier, lang)
            key = identifier(dest, lang)
            if key in self.slots:
                need(mode in {"bind","assign"} and key not in self.fixed, "shadowed or fixed window binding")
            else:
                need(mode != "assign", "unknown assignment target")
            if mode == "fixed":
                self.fixed.add(key)
            ref = self.expr(value)
            self.slots[key] = self.add("define", dest, value=ref, declared=declared)

    def helper_call(self, node):
        if not self.links or node.type not in ("call", "call_expression", "method_invocation"):
            return False
        if self.lang == "java":
            name = node.child_by_field_name("name")
            return not node.child_by_field_name("object") or name.text not in (b"length", b"substring")
        target = node.child_by_field_name("function")
        need(target)
        if self.lang in {"python", "go"} and target.text == b"len":
            return False
        if self.prefix and target.text == self.prefix.encode():
            return False
        return target.type not in ("member_expression", "field_expression")

    def invoke(self, node, depth):
        from copy import copy
        from .scalar_frames import MAX_CALLS
        file, fn, name, args = self.links.resolve(self.owner, node, self.slots, self.stack)
        limit(self.links.calls <= MAX_CALLS)
        params, rows, returned, declared = self.links.body(fn)
        need(len(params) == len(args), "scalar helper arity mismatch")
        if not self.links.book and self.lang in _ECMA | {"python"}:
            _external(self.owner, {name})
        arguments = [self.expr(arg, depth+1) for arg in args]
        first = len(self.nodes)
        # Each expansion has fresh lexical bindings. Only the append-only node
        # stream and the query's source resolver are shared with its caller.
        child = copy(self)
        child.owner, child.file, child.stack = fn, file, (*self.stack, fn)
        child.fixed, child.slots = set(), {}
        child.check_owner()
        for i, (param, kind) in enumerate(params):
            child.slots[param.text] = child.add("parameter", param, actual=arguments[i], declared=kind)
            if self.lang == "rust":
                child.fixed.add(param.text)
        child.lower(rows)
        result = child.expr(returned)
        return self.add("invoke", node, scope=_at(file, fn), first=first, arguments=arguments,
                        result=result, declared=declared)

    def add(self, op, node, **data):
        limit(len(self.nodes) < 128)
        self.nodes.append(dict(op=op, site=_at(self.file, node), **data))
        return len(self.nodes) - 1

    def expr(self, expr, depth=0):
        limit(depth <= 20)
        node, lang = _unwrap(expr), self.lang
        kind = node.type
        if kind == "identifier":
            key = identifier(node, lang)
            need(key in self.slots, "unknown text or index binding")
            return self.add("read", node, source=self.slots[key])
        if kind in _TEXT or lang == "sql" and kind == "literal" and node.text.startswith(b"'"):
            return self.add("text", node, widths=_literal(node, lang))
        if kind in _NUMBERS or lang == "sql" and kind == "literal":
            need(re.fullmatch(rb"0|[1-9][0-9]{0,4}", node.text), "expected a nonnegative integer endpoint")
            return self.add("number", node, value=int(node.text))
        if self.helper_call(node):
            return self.invoke(node, depth)
        parse = lambda n:self.expr(n,depth+1)
        if kind in ("binary_expression","binary_operator"):
            tokens = parts(node)
            need(len(tokens) == 3 and tokens[1].type in {"+","-","*"})
            op = {"+":"add","-":"sub","*":"mul"}[tokens[1].type]
            return self.add(op, node, left=parse(tokens[0]), right=parse(tokens[2]))
        if lang == "sql":
            need(kind == "invocation")
            items = parts(node)
            need(len(items) in (6,8) and items[0].type == "object_reference"
                 and items[0].text.lower() in {b"substr", b"substring"}
                 and items[1].type == "(" and items[-1].type == ")"
                 and all(t.type == "," for t in items[3:-1:2]))
            args = [_one(arg) for arg in items[2:-1:2]]
            return self.window(node, "sqlite-substr", args[0], args[1], args[2] if len(args)>2 else None, parse)
        if lang == "python" and kind == "subscript":
            tokens = parts(node)
            need(len(tokens) == 4 and tokens[2].type == "slice")
            a,b = _limits(parts(tokens[2]), ":")
            return self.window(node, "python-slice", tokens[0], a, b, parse)
        if lang == "rust" and kind == "reference_expression":
            tokens = parts(node)
            need(len(tokens) == 2 and tokens[0].type == "&" and tokens[1].type == "index_expression")
            args = parts(tokens[1])
            need(len(args) == 4 and args[2].type == "range_expression")
            a,b = _limits(parts(args[2]), "..")
            return self.window(node, "rust-range", args[0], a, b, parse)
        if lang == "go" and kind == "slice_expression":
            tokens = parts(node)
            need(len(tokens) >= 4 and tokens[1].type == "[" and tokens[-1].type == "]")
            a,b = _limits(tokens[2:-1], ":")
            return self.window(node, "go-slice", tokens[0], a, b, parse)
        if lang in {"python","go","c"}:
            name, args = call(node, lang)
            if lang == "c":
                need(name == self.prefix.encode() and len(args) == 2)
                return self.window(node, "byte-prefix", args[0], None, args[1], parse)
            need(name == b"len" and len(args) == 1 and "len" not in self.names and name not in self.slots)
            if self.links:
                self.links.check_markers(self.owner, {b"len"})
            if lang == "python":
                _external(self.owner, {b"len"})
            return self.add("length", node, value=parse(args[0]))
        if lang in _ECMA and kind == "member_expression":
            fields = parts(node)
            need(len(fields) == 3 and fields[1].type == "." and fields[2].text == b"length")
            return self.add("length", node, value=parse(fields[0]))
        args = arguments(node, lang)
        if lang == "java":
            recv, method = node.child_by_field_name("object"), node.child_by_field_name("name")
            need(recv and method and children(node) == [recv,method,node.child_by_field_name("arguments")])
        else:
            fn = node.child_by_field_name("function")
            need(fn and fn.type in ("member_expression","field_expression"))
            fields = parts(fn)
            need(len(fields) == 3 and fields[1].type == ".")
            recv, method = fields[0], fields[2]
        if not args and method.text in {b"length", b"len", b"size"}:
            need((lang == "java" and method.text == b"length") or (lang == "rust" and method.text == b"len")
                 or (lang == "cpp" and method.text in {b"size", b"length"}))
            return self.add("length", node, value=parse(recv))
        if lang == "java":
            need(method.text == b"substring")
            op = "java-substring"
        elif lang in _ECMA:
            need(method.text in (b"slice", b"substring"))
            op = "js-slice" if method.text == b"slice" else "js-substring"
        else:
            need(lang == "cpp" and method.text == b"substr")
            op = "cpp-substr"
        need(1 <= len(args) <= 2)
        return self.window(node, op, recv, args[0], args[1] if len(args)>1 else None, parse)

    def window(self, node, method, src, a, b, parse):
        return self.add("cut", node, method=method, source=parse(src),
                        start=parse(a) if a else None, end=parse(b) if b else None)
