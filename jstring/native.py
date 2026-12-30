"""Bounded, local source interpretation for Go, Rust, C and C++."""
from __future__ import annotations

from bisect import bisect_left

from tree_sitter import Node

from .decision_errors import require_individual
from .model import MAX_LENGTH, Value, cache_arg, children, concat, join, literal, step, text, traced, unknown
from .native_links import Links, name
from .snapshot import Memo

_FUNCTIONS = {"function_declaration", "method_declaration", "function_definition", "function_item"}
_BLOCKS = {"compound_statement", "block", "statement_list"}
_WRITES = {"assignment_statement", "assignment_expression", "compound_assignment_expr",
           "update_expression", "inc_statement", "dec_statement"}
_BARRIERS = _WRITES | {"func_literal", "lambda_expression", "closure_expression", "macro_invocation",
                      "reference_expression", "statement_expression", "match_expression", "let_condition",
                      "loop_expression", "for_expression", "while_expression", "compound_statement",
                      "let_declaration", "const_item"}
_STRINGS = {"interpreted_string_literal", "raw_string_literal", "string_literal"}
_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", '"': '"', "\\": "\\", "'": "'"}
_UNKNOWN = unknown("unsupported or dynamic expression")


def _walk(n: Node):
    pending = [n]
    while pending:
        cur = pending.pop()
        yield cur
        pending.extend(children(cur))


def _literal(node: Node, lang: str) -> Value:
    raw = text(node)
    if node.type == "raw_string_literal":
        if lang == "go" and raw.startswith("`"):
            return literal(raw[1:-1].replace("\r", ""))
        if lang == "rust" and raw.startswith("r"):
            return literal(raw[raw.index('"') + 1:raw.rindex('"')].replace("\r\n", "\n"))
        if lang == "cpp" and raw.startswith('R"'):
            return literal(raw[raw.index("(") + 1:raw.rindex(")")])
        return unknown("unsupported raw string encoding")
    if not raw.startswith('"'):
        return unknown("unsupported string encoding")
    body = raw[1:-1]
    if lang == "rust":
        body = body.replace("\r\n", "\n")
    if "\\" not in body:
        return literal(body)
    if len(body) > MAX_LENGTH * 2:
        return unknown("escaped string length limit")
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\":
            i += 1
            if i >= len(body) or body[i] not in _ESCAPES:
                return unknown("unsupported string escape")
            c = _ESCAPES[body[i]]
        out.append(c)
        i += 1
    return literal("".join(out))


def _one(n: Node) -> Node:
    if n.type in {"expression_list", "expression_statement", "else_clause"}:
        parts = children(n)
        if len(parts) == 1:
            return parts[0]
    return n


class _Flow:
    def __init__(self, targets, language, index, file):
        self.lang = language
        self.index = index
        self.file = file
        self.answers = {t: unknown("unsupported scope or control flow") for t in targets}
        self.starts = sorted(t.start_byte for t in targets)
        self.escaped = set()

    def name(self, node):
        return name(node, self.lang)

    def reference(self, node, env, args=None):
        if node.type == "identifier":
            key = self.name(node)
        elif node.type == "scoped_identifier" and self.lang == "rust":
            key = self.name(node).removeprefix("self::")
        else:
            return _UNKNOWN
        if key in self.escaped:
            return unknown("possible alias: " + key)
        if key in env:
            return env[key] if args is None else unknown("shadowed function: " + key)
        return self.index.resolve(self.file, key, args)

    @traced(1)
    def value(self, n, env, depth=0):
        if depth >= 48:
            return unknown("expression depth limit exceeded")

        def sub(node):
            return self.value(node, env, depth + 1)

        kind = n.type
        field = n.child_by_field_name
        if kind in _STRINGS:
            return _literal(n, self.lang)
        if kind in {"identifier", "scoped_identifier"}:
            return self.reference(n, env)
        if kind == "call_expression" and not field("type_arguments"):
            args = []
            for arg in children(field("arguments")):
                value = sub(arg)
                if value.reason:
                    return value
                args.append(value)
            return self.reference(field("function"), env, tuple(args))
        if kind == "parenthesized_expression" and len(parts := children(n)) == 1:
            return sub(parts[0])
        if kind == "concatenated_string":
            result = literal("")
            for part in children(n):
                if part.type not in {"string_literal", "raw_string_literal"}:
                    return unknown("unsupported macro in string")
                result = concat(result, sub(part))
                if result.reason:
                    break
            return result
        if kind == "binary_expression" and self.lang in ("go", "cpp") and text(field("operator")) == "+":
            left = sub(field("left"))
            return left if left.reason else concat(left, sub(field("right")))
        if kind == "conditional_expression" and field("consequence") and field("alternative"):
            return join(sub(field("consequence")), sub(field("alternative")))
        if kind == "if_expression" and field("alternative"):
            yes, no = field("consequence"), _one(field("alternative"))
            if yes.type == no.type == "block" and len(children(yes)) == len(children(no)) == 1:
                return join(sub(children(yes)[0]), sub(children(no)[0]))
        return _UNKNOWN

    def invalidate(self, n, env, *, escape=False):
        declaration = n.type in {"let_declaration", "const_item", "declaration"}
        for part in _walk(n):
            if part.type in {"macro_invocation", "macro_definition"}:
                # A local macro may capture a name that isn't an argument.
                self.escaped.update(env)
            if part.type == "identifier":
                name = self.name(part)
                # Unsupported destructuring or a reference declaration can
                # hide an imported binding that has not been looked up yet.
                if name in env or declaration:
                    env[name] = unknown("unsupported write or control flow: " + name)
                    if escape:
                        self.escaped.add(name)

    def expression(self, n, env):
        # Observe every requested child at the same snapshot only if no
        # subexpression could alter a local during evaluation.
        parts = list(_walk(n))
        if any(p.type in _BARRIERS or (
            p.type in {"unary_expression", "pointer_expression"} and p.text.startswith(b"&")
        ) for p in parts):
            self.invalidate(n, env, escape=True)
            return _UNKNOWN
        calls = [p for p in parts if p.type == "call_expression"]
        if self.lang == "cpp" and len(calls) > 1 and any(
            self.value(call, env).reason for call in calls if call != n
        ):
            self.invalidate(n, env, escape=True)
            return _UNKNOWN
        for part in parts:
            if part in self.answers:
                self.answers[part] = self.value(part, env)
        result = self.answers.get(n) or self.value(n, env)
        # A C++ argument may be passed by non-const reference, even without '&'.
        if self.lang == "cpp" and calls:
            self.invalidate(calls[0], env, escape=True)
        return result

    def bind(self, name, expr, env, shadow, *, c_style=False, supported=True):
        if not name or name.type != "identifier":
            if expr:
                self.invalidate(expr, env, escape=True)
            return
        key = self.name(name)
        shadow.setdefault(key, env.get(key))
        if c_style:
            env[key] = unknown("uninitialized local")
            if not supported:
                # Including a custom operator= later in this function.
                self.escaped.add(key)
                if expr:
                    self.invalidate(expr, env, escape=True)
        val = self.expression(expr, env) if expr else unknown("uninitialized local")
        env[key] = step("declare", name, val if supported else unknown("unsupported declaration"))

    def declaration(self, n, env, shadow, *, top=False):
        field = n.child_by_field_name
        kind = n.type
        if kind in {"var_declaration", "const_declaration", "var_spec_list"}:
            for part in children(n):
                self.declaration(part, env, shadow, top=top)
        elif kind in {"const_spec", "var_spec", "short_var_declaration"}:
            if kind == "short_var_declaration":
                names, expr = children(field("left")), field("right")
            else:
                names, expr = n.children_by_field_name("name"), field("value")
            if len(names) == 1:
                self.bind(names[0], _one(expr) if expr else None, env, shadow)
            else:
                # Multiple assignment has simultaneous reads and may also
                # redeclare names. Do not leak an older value through it.
                for name in names:
                    self.bind(name, None, env, shadow)
                if expr:
                    self.invalidate(expr, env, escape=True)
        elif kind in {"let_declaration", "const_item"}:
            name = field("pattern") or field("name")
            if name and name.type == "identifier" and not field("alternative"):
                self.bind(name, field("value"), env, shadow)
            else:
                self.invalidate(n, env, escape=True)
        elif kind == "declaration":
            qualifiers = {text(p) for p in children(n) if p.type in {"type_qualifier", "storage_class_specifier"}}
            typ = text(field("type")) if field("type") else ""
            for var in n.children_by_field_name("declarator"):
                init = var.type == "init_declarator"
                declarator = var.child_by_field_name("declarator") if init else var
                expr = var.child_by_field_name("value") if init else None
                if not declarator:
                    self.invalidate(n, env, escape=True)
                    continue
                name = declarator
                valid = typ in {"std::string", "auto"} and self.lang == "cpp"
                if declarator.type in {"pointer_declarator", "array_declarator"}:
                    name = declarator.child_by_field_name("declarator")
                    valid = typ == "char" and "const" in qualifiers
                    if declarator.type == "array_declarator" and declarator.child_by_field_name("size"):
                        valid = False
                if not name or name.type != "identifier":
                    self.invalidate(n, env, escape=True)
                    continue
                if top:
                    valid &= ("constexpr" in qualifiers or
                              (declarator.type == "array_declarator" and "const" in qualifiers) or
                              (declarator.type == "pointer_declarator"
                               and any(p.text == b"const" for p in children(declarator))))
                elif "static" in qualifiers:
                    valid = False
                if typ == "std::string" and expr and expr.type in {"argument_list", "initializer_list"}:
                    arguments = children(expr)
                    if len(arguments) == 1:
                        expr = arguments[0]
                self.bind(name, expr, env, shadow, c_style=True, supported=valid)

    def branch(self, n, env):
        condition = n.child_by_field_name("condition")
        if n.child_by_field_name("initializer") or any(p.type in {"declaration", "let_condition"}
                                                       for p in _walk(condition)):
            self.invalidate(n, env, escape=True)
            return
        self.expression(condition, env)
        yes = env.copy()
        self.statement(n.child_by_field_name("consequence"), yes, {})
        other = n.child_by_field_name("alternative")
        if other:
            self.statement(_one(other), env, {})
        choice = object()
        for key in env.keys() | yes.keys():
            a, b = yes.get(key, _UNKNOWN), env.get(key, _UNKNOWN)
            env[key] = a if a is b else join(a, b, choice)

    def statement(self, n, env, shadow):
        n = _one(n)
        kind = n.type
        if kind in _BLOCKS:
            saved = {}
            for child in children(n):
                self.statement(child, env, saved)
            for key, old in saved.items():
                if old is None:
                    env.pop(key, None)
                else:
                    env[key] = old
        elif kind in {"declaration", "const_declaration", "var_declaration",
                      "short_var_declaration", "let_declaration", "const_item"}:
            self.declaration(n, env, shadow)
        elif kind in _WRITES:
            left, right = n.child_by_field_name("left"), n.child_by_field_name("right")
            if not left or not right or (left := _one(left)).type != "identifier":
                self.invalidate(n, env, escape=True)
                return
            key = self.name(left)
            before = env.get(key, _UNKNOWN)
            rhs = self.expression(_one(right), env)
            op = n.child_by_field_name("operator")
            if key in env:
                if not op or text(op) == "=":
                    value = rhs
                elif text(op) == "+=" and self.lang in {"go", "cpp"}:
                    value = concat(before, rhs)
                else:
                    value = _UNKNOWN
                env[key] = step("assign", n, value)
        elif kind in {"if_statement", "if_expression"}:
            self.branch(n, env)
        elif kind in {"call_expression", "return_statement", "return_expression", "macro_invocation"}:
            self.expression(n, env)
        else:
            self.invalidate(n, env, escape=True)

    def run(self, nodes):
        for n in nodes:
            if n.type in {"const_declaration", "declaration", "const_item"}:
                # Top-level references use the index, even in the defining
                # file, so duplicate declarations cannot be overwritten.
                pos = bisect_left(self.starts, n.start_byte)
                if pos < len(self.starts) and self.starts[pos] < n.end_byte:
                    self.declaration(n, {}, {}, top=True)
                    self.escaped.clear()
            elif n.type in _FUNCTIONS:
                body = n.child_by_field_name("body")
                if not body:
                    continue
                pos = bisect_left(self.starts, body.start_byte)
                if pos == len(self.starts) or self.starts[pos] >= body.end_byte:
                    continue
                env = {}
                for child in children(n):
                    if child != body:
                        for part in _walk(child):
                            if part.type == "identifier" and part != n.child_by_field_name("name"):
                                env[self.name(part)] = unknown("parameter or local binding")
                if any(p.type in {"goto_statement", "labeled_statement", "preproc_if", "preproc_ifdef",
                                  "function_item", "use_declaration", "mod_item", "macro_definition"}
                       for p in _walk(body)):
                    continue
                before = self.escaped.copy()
                self.statement(body, env, {})
                self.escaped = before
        return self.answers


class Index:
    """Look up constants and single-expression functions in explicit files."""

    def __init__(self, files: dict[str, Node], languages: dict[str, str]):
        self.files = files
        self.languages = languages
        self.links = Links(files, languages)
        self.memo = Memo()

    def resolve(self, file, key, args):
        item = self.links.lookup(file, key)
        if not item or (args is None) != (item.params is None):
            return unknown("unresolved or ambiguous declaration: " + key)
        if args is not None and len(args) != len(item.params):
            return unknown("argument count mismatch: " + key)

        def compute():
            if any(p.type in _BARRIERS or p.type in {"conditional_expression", "if_expression"}
                   or (args is None and p.type == "call_expression") for p in _walk(item.expr)):
                return unknown("unsupported definition: " + key)
            flow = _Flow([], self.languages[item.file], self, item.file)
            value = flow.value(item.expr, dict(zip(item.params or (), args or (), strict=True)))
            site = item.expr.parent
            if site.type == "expression_list":  # Go wraps one RHS/return in an expression list.
                site = site.parent
            if item.params is None:
                return step("field", site, value)
            if site.type not in {"return_statement", "return_expression"}:
                site = item.expr  # Rust tail expression
            return step("return", site, value)

        cache_key = (item, tuple(map(cache_arg, args))) if args else None
        return self.memo.resolve((item, args), compute, cache_key=cache_key)

    def evaluate(self, file: str, targets: list[Node]) -> dict[Node, Value]:
        language = self.languages[file]
        if file in self.links.blocked:
            return {t: unknown("preprocessing required") for t in targets}
        try:
            return _Flow(targets, language, self, file).run(self.links.nodes[file])
        except RecursionError:
            require_individual()
            return {t: unknown("nesting limit exceeded") for t in targets}


def evaluate(root: Node, targets: list[Node], language: str) -> dict[Node, Value]:
    """Interpret local scalar strings in a single source snapshot."""
    return Index({"": root}, {"": language}).evaluate("", targets)
