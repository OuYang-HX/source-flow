"""Small, independent cross-check for straight-line scalar programs.

Tree-sitter supplies statement boundaries and bytes. A restricted expression
reader computes each function's return in terms of its own inputs. Only the
snapshot query follows incoming edges, one complete argument vector at a time.
"""
from dataclasses import dataclass
import re

from tree_sitter import Parser

from jstring.languages import grammar


Span = tuple[int, int]
Value = frozenset[Span]
_JS = {"javascript", "typescript", "tsx", "arkts"}
_COMMENTS = {"comment", "line_comment", "block_comment"}


def require(condition):
    if not condition:
        raise ValueError("outside classroom subset")


def children(node):
    return [n for n in node.named_children if n.type not in _COMMENTS]


def tokens(node, stop=None):
    pending = [node]
    result = []
    while pending:
        n = pending.pop()
        if n.type in _COMMENTS or (stop is not None and n.start_byte >= stop):
            continue
        if n.child_count:
            pending.extend(reversed(n.children))
        elif n.end_byte > n.start_byte:
            result.append(n)
    return result


def word(node):
    return node.text.decode()


def span(nodes):
    return nodes[0].start_byte, nodes[-1].end_byte


@dataclass
class Function:
    params: dict[str, Span]
    statements: list
    result: Value | None = None


def definitions(language, root):
    nodes = children(root)
    if language == "java":
        require(len(nodes) == 1 and nodes[0].type == "class_declaration")
        nodes = children(nodes[0].child_by_field_name("body"))
    if language == "go" and nodes and nodes[0].type == "package_clause":
        nodes.pop(0)
    functions = {}
    for node in nodes:
        require(node.type in {"function_definition", "function_declaration",
                              "function_item", "method_declaration"})
        body = node.child_by_field_name("body")
        require(body is not None)
        header = tokens(node, body.start_byte)
        words = list(map(word, header))
        left, right = words.index("("), words.index(")")
        prefix, suffix = words[:left - 1], words[right + 1:]
        name = words[left - 1]
        require(name.isidentifier() and name not in functions)
        if language == "java":
            require("static" in prefix and prefix[-1] in {"int", "void"})
            require(set(prefix[:-1]) <= {"static", "public", "private", "final", "protected"})
            require(not suffix)
        elif language in {"c", "cpp"}:
            require(prefix[-1] in {"int", "void"} and prefix[:-1] in ([], ["static"]))
            require(not suffix)
        elif language == "python":
            require(prefix == ["def"] and suffix in ([":"], ["->", "int", ":"]))
        elif language == "go":
            require(prefix == ["func"] and suffix in ([], ["int"]))
        elif language == "rust":
            require(prefix in (["fn"], ["pub", "fn"]) and suffix in ([], ["->", "i32"]))
        else:
            require(prefix == ["function"] and suffix in ([], [":", "number"], [":", "void"]))

        params = {}
        i = left + 1
        if language in {"c", "cpp"} and words[i:right] == ["void"]:
            i = right
        while i < right:
            j = words.index(",", i, right) if "," in words[i:right] else right
            part = words[i:j]
            if language in {"c", "cpp", "java"}:
                require(part[:-1] in (["int"], ["final", "int"], ["const", "int"]))
                param = header[j - 1]
            else:
                param = header[i]
                if language == "go":
                    require(part[1:] == ["int"] or (len(part) == 1 and j < right))
                elif language == "rust":
                    require(part[1:] == [":", "i32"])
                else:
                    kind = "int" if language == "python" else "number"
                    require(part[1:] in ([], [":", kind]))
            key = word(param)
            require(key.isidentifier() and key not in params)
            params[key] = param.start_byte, param.end_byte
            i = j + 1
        statements = children(body)
        if language == "go" and statements and statements[0].type == "statement_list":
            statements = children(statements[0])
        functions[name] = Function(params, statements)
    require(0 < len(functions) <= 64)
    return functions


def substitute(value, params, args):
    bindings = dict(zip(params.values(), args, strict=True))
    return frozenset(x for leaf in value for x in bindings.get(leaf, (leaf,)))


class Reader:
    """Parse a single statement RHS, recording complete actuals before substitution."""

    def __init__(self, program, owner, env, items):
        self.program, self.owner, self.env = program, owner, env
        self.items, self.pos = items, 0
        self.words = list(map(word, items))

    def take(self, token):
        if self.pos < len(self.items) and self.words[self.pos] == token:
            self.pos += 1
            return True
        return False

    def expr(self):
        value = self.atom()
        while self.take("+"):
            value |= self.atom()
        return value

    def atom(self):
        first = self.pos
        if self.take("("):
            value = self.expr()
            require(self.take(")"))
            return value
        name = self.words[first]
        self.pos += 1
        if re.fullmatch("[0-9]+", name):
            return frozenset([span(self.items[first:self.pos])])
        require(name.isidentifier())
        if self.take("("):
            return self.call(name, False)
        return self.env[name]

    def call(self, name, discarded):
        require(name not in self.env)
        args = []
        if not self.take(")"):
            while True:
                begin = self.pos
                args.append(self.expr())
                if span(self.items[begin:self.pos]) == self.program.target:
                    self.program.actual = args[-1]
                if self.take(")"):
                    break
                require(self.take(","))
        if discarded and name not in self.program.functions:
            return None
        target = self.program.summarize(name)
        require(len(args) == len(target.params))
        self.program.incoming[name].append((self.owner, args))
        require(discarded or target.result is not None)
        if not discarded:
            return substitute(target.result, target.params, args)


class Program:
    def __init__(self, language, functions, target):
        self.language, self.functions, self.target = language, functions, target
        self.incoming = {name: [] for name in functions}
        self.active, self.done = set(), set()
        self.actual = self.read = None

    def summarize(self, name):
        fn = self.functions[name]
        if name in self.done:
            return fn
        require(name not in self.active)
        self.active.add(name)
        env = {key: frozenset([loc]) for key, loc in fn.params.items()}
        for index, statement in enumerate(fn.statements):
            items = tokens(statement)
            if not items:
                continue
            require(fn.result is None)
            terminated = word(items[-1]) == ";"
            if terminated:
                items.pop()
            words = list(map(word, items))
            tail = (self.language == "rust" and index == len(fn.statements) - 1
                    and not terminated and "=" not in words)
            if words[0] == "return" or tail:
                rhs = items[int(words[0] == "return"):]
                reader = Reader(self, name, env, rhs)
                fn.result = reader.expr()
                if len(rhs) == 1 and word(rhs[0]) in env and span(rhs) == self.target:
                    self.read = name
            elif "=" in words or ":=" in words:
                op = ":=" if ":=" in words else "="
                cut = words.index(op)
                lhs = words[:cut]
                if lhs[-2:] in ([":", "number"], [":", "i32"], [":", "int"]):
                    lhs = lhs[:-2]
                if self.language == "go" and lhs[-1] == "int":
                    lhs.pop()
                key = lhs[-1]
                require(key.isidentifier() and key not in self.functions)
                require(lhs[:-1] in ([], ["int"], ["final", "int"], ["const", "int"],
                                     ["var"], ["let"], ["let", "mut"], ["const"], ["auto"]))
                if len(lhs) == 1 and self.language != "python" and op == "=":
                    require(key in env)
                reader = Reader(self, name, env, items[cut + 1:])
                env[key] = reader.expr()
            else:
                reader = Reader(self, name, env, items)
                require(words[0].isidentifier() and words[1] == "(")
                reader.pos = 2
                reader.call(words[0], True)
            require(reader.pos == len(reader.items))
        self.active.remove(name)
        self.done.add(name)
        return fn

    def answer(self, snapshot):
        for name in self.functions:
            self.summarize(name)
        if snapshot:
            require(self.read is not None)
            pending = [(self.read, self.functions[self.read].result)]
        else:
            require(self.actual is not None)
            pending = [(None, self.actual)]
        formals = {p for fn in self.functions.values() for p in fn.params.values()}
        seen, kinds, leaves = set(), set(), set()
        work = 0
        while pending:
            owner, value = pending.pop()
            if (owner, value) in seen:
                continue
            seen.add((owner, value))
            parameter = not value.isdisjoint(formals)
            if owner and parameter and self.incoming[owner]:
                for caller, args in self.incoming[owner]:
                    work += len(value) + sum(map(len, args))
                    require(work <= 100_000)
                    pending.append((caller, substitute(value, self.functions[owner].params, args)))
            else:
                leaves.update(value)
                kinds.add("parameter-component" if parameter else "literal-only")
        return {"expected": "mixed" if len(kinds) > 1 else kinds.pop(),
                "leaves": [list(pair) for pair in sorted(leaves)]}


def check(language: str, source: str, start: int, end: int, *, snapshot: bool):
    """Return a byte-based cross-check or abstain on unsupported inputs."""
    if language not in _JS | {"java", "python", "c", "cpp", "go", "rust"}:
        return None
    try:
        require(len(source) <= 16_384)
        data = source.encode()
        require(0 <= start < end <= len(data))
        root = Parser(grammar(language)).parse(data).root_node
        require(not root.has_error and root.descendant_count <= 4096)
        return Program(language, definitions(language, root), (start, end)).answer(snapshot)
    except (ImportError, ValueError, KeyError, IndexError, RecursionError):
        return None
