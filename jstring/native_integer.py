"""Read a selected integer argument through ordinary by-value C/C++ helpers."""
import re

from . import handle_syntax as syntax
from .arguments import _at
from .decision_errors import Unsupported, Exhausted
from .direct_calls import parameters
from .int_arithmetic import Arithmetic
from .model import children
from .native_text_plan import _check_file
from .predicates import parts
from .structure import enclosing
from .ticket_returns import _header, _one, _return_expression

_TYPES = {b"signed char":"i8", b"unsigned char":"u8", b"short":"i16", b"signed short":"i16",
          b"short int":"i16", b"signed short int":"i16", b"unsigned short":"u16",
          b"unsigned short int":"u16", b"int":"i32", b"signed":"i32", b"signed int":"i32",
          b"unsigned":"u32", b"unsigned int":"u32"}
_SHAPE = "expected a plain local integer declaration or assignment"
_TYPE = "expected signed or unsigned char, short or int under the declared widths"
_LITERAL = re.compile(rb"([+-]?)(0|[1-9][0-9]{0,9})([uU]?)")


def _need(ok, message=_SHAPE):
    if not ok:
        raise Unsupported(message)


def _limit(ok):
    if not ok:
        raise Exhausted("integer source budget exceeded")


def _type(node):
    _need(node and node.type in ("primitive_type","sized_type_specifier"), _TYPE)
    _limit(node.end_byte - node.start_byte <= 64)
    kind = _TYPES.get(b" ".join(node.text.split()))
    _need(kind, _TYPE)
    return kind


class Program(Arithmetic):
    def __init__(self, callers, file, node, lang):
        super().__init__(file)
        _need(lang in ("c","cpp"), "expected native integer syntax")
        self.callers, self.lang, self.site = callers, lang, node
        self.owner = enclosing(node)
        self.functions = syntax.module(callers.ev, file, lang, self.owner)
        _check_file(callers.ev.root_of(file), False)
        selected, self.args = syntax.call(node, lang)
        key = syntax.identifier(node.child_by_field_name("function"), lang)
        _need(selected == key and key.decode() not in self.functions,
              "expected a distinct observation call")
        self.reserved = set(self.functions) | {key.decode()}
        _need(node.parent and node.parent.type == "expression_statement" and children(node.parent) == [node],
              "expected a direct observation statement")
        self.layouts, self.calls, self.active = {}, [], []
        self.work = 0

    def name(self, node):
        key = syntax.identifier(node, self.lang)
        _need(key.decode() not in self.reserved, "shadowed integer helper")
        return key

    def layout(self, fn):
        if fn not in self.layouts:
            _limit(fn.descendant_count <= 2048 and len(self.layouts) < 32)
            typ = fn.child_by_field_name("type")
            kind = None if fn == self.owner else _type(typ)
            body, formals = _header(fn, self.lang, procedure=fn == self.owner, scalar=typ.text if kind else None)
            params = parameters(fn, self.lang)
            _limit(len(params) <= 8)
            declared = []
            for p in params:
                decl = p.parent
                t = decl.child_by_field_name("type")
                _need(decl.parent == formals and parts(decl) == [t,p], _TYPE)
                declared.append((self.name(p), _type(t), p))
            _need(len({key for key,_,_ in declared}) == len(params))
            rows = children(body)
            _limit(len(rows) <= 96)
            _need(rows)
            self.layouts[fn] = kind, declared, rows
        return self.layouts[fn]

    def assign(self, stmt, env, fixed):
        if stmt.type == "expression_statement":
            dst, expr, mode = syntax.statement(stmt, self.lang)
            _need(dst and mode == "assign")
            key = self.name(dst)
            _need(key in env and key not in fixed)
            kind = env[key].kind
        else:
            seq = parts(stmt)
            _need(stmt.type == "declaration" and len(seq) in (3,4) and seq[-1].type == ";")
            _need(len(seq) == 3 or seq[0].type == "type_qualifier" and seq[0].text == b"const")
            kind = _type(seq[-3])
            init = parts(seq[-2])
            _need(seq[-2].type == "init_declarator" and len(init) == 3 and init[1].type == "=")
            dst, expr = init[0], init[2]
            key = self.name(dst)
            _need(key not in env)
            if len(seq) == 4:
                fixed.add(key)
        env[key] = self.convert(dst, self.read(expr, env), kind)

    def execute(self, fn, values=(), index=None):
        kind, params, rows = self.layout(fn)
        _need(len(params) == len(values), "unexpected integer parameters")
        env = {key:self.convert(p,v,t) for (key,t,p),v in zip(params,values,strict=True)}
        fixed = set()
        self.active.append(fn)
        try:
            for stmt in rows if kind is None else rows[:-1]:
                if stmt == self.site.parent:
                    _need(index < len(self.args) <= 8, "missing integer argument")
                    return [self.read(a, env, terminal=i == index) for i,a in enumerate(self.args)][index]
                self.assign(stmt, env, fixed)
            _need(kind is not None, "observation outside the ordinary prefix")
            expr = _return_expression(rows[-1], self.lang)
            return self.convert(rows[-1], self.read(expr, env), kind)
        finally:
            self.active.pop()

    def read(self, node, env, depth=0, *, terminal=False):
        self.work += 1
        _limit(depth <= 24 and self.work <= 2048 and node.child_count <= 64)
        if node.type == "identifier":
            key = self.name(node)
            _need(key in env, "unbound integer")
            return env[key]
        if node.type == "parenthesized_expression":
            return self.read(_one(node), env, depth + 1, terminal=terminal)
        if node.type == "number_literal":
            _limit(node.end_byte - node.start_byte <= 16)
            match = _LITERAL.fullmatch(node.text)
            _need(match, "expected a decimal int or unsigned int literal")
            sign, digits, suffix = match.groups()
            value = self.literal(node, int(digits), "u32" if suffix else "i32")
            return self.unary(node, "-", value) if sign == b"-" else value
        if node.type == "call_expression":
            name, args = syntax.call(node, self.lang)
            _limit(len(self.calls) < 64 and len(self.active) <= 6 and len(args) <= 8)
            fn = self.functions.get(name.decode())
            _need(fn is not None and fn not in self.active, "unknown or recursive integer helper")
            target = self.callers.resolver.resolve(self.file, node)
            _need(target.file == self.file and target.unit == fn and target.arguments == args
                  and len(args) == len(target.params), "ambiguous integer helper")
            self.calls.append(dict(site=_at(self.file, node), target=_at(self.file, fn)))
            return self.execute(fn, tuple(self.read(a, env, depth + 1) for a in args))
        seq = parts(node)
        if node.type == "cast_expression":
            _need(len(seq) == 4 and seq[0].type == "(" and seq[2].type == ")"
                  and seq[1].type == "type_descriptor", _TYPE)
            kind = _type(_one(seq[1]))
            return self.convert(node, self.read(seq[3], env, depth + 1), kind, terminal=terminal)
        if node.type == "unary_expression" and len(seq) == 2:
            return self.unary(node, seq[0].type, self.read(seq[1], env, depth + 1))
        _need(node.type == "binary_expression" and len(seq) == 3 and seq[1].type in ("+","-","*","<<",">>"),
              "unsupported integer expression")
        return self.binary(node, seq[1].type, self.read(seq[0], env, depth + 1),
                           self.read(seq[2], env, depth + 1), terminal=terminal)
