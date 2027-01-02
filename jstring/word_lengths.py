"""Language-sized length predicates over the same arbitrary words as other guards."""
from .handle_guards import _unwrap
from .model import children
from .name_checks import _ECMA
from .predicates import parts
from .word_conditions import _ALL, _Paths, _need

NOTE = ("ordinary Unicode scalar text, valid UTF-8 in Go, no unpaired surrogates, "
        "native length units and unmodified standard operations")
UNITS = {"java":"utf16", "python":"scalar", "go":"utf8", **dict.fromkeys(_ECMA,"utf16")}
COLUMNS = {"utf8":4, "utf16":2, "scalar":1}
_REVERSE = {"<":">", "<=":">=", ">":"<", ">=":"<="}
_LITERAL = {"decimal_integer_literal","integer","number","int_literal"}


def width(c, unit):
    if unit == "scalar":
        return 1
    n = ord(c)
    if unit == "utf16":
        return 1 + int(n > 0xffff)
    return 1 + (n > 0x7f) + (n > 0x7ff) + (n > 0xffff)


class LengthPaths(_Paths):
    def method(self, node):
        if self.unit.lang == "java":
            from .accumulator_origins import _member
            receiver,name,args = _member(node,"java")
            if name == b"isEmpty":
                _need(not args)
                return self.record(node,"length-eq",receiver,None,0)
        return super().method(node)

    def argument(self, expr):
        lang = self.unit.lang
        if lang == "java":
            from .accumulator_origins import _member
            receiver,name,args = _member(expr,lang)
            _need(name == b"length" and not args)
            return receiver
        if lang in _ECMA:
            seq = parts(expr)
            _need(expr.type=="member_expression" and len(seq)==3 and seq[1].type=="."
                  and seq[2].type=="property_identifier" and seq[2].text==b"length")
            return seq[0]
        fn, args = expr.child_by_field_name("function"), expr.child_by_field_name("arguments")
        _need(lang in ("python","go") and expr.type in ("call","call_expression")
              and fn and fn.type=="identifier" and fn.text==b"len" and args
              and parts(expr)==[fn,args] and len(children(args))==1)
        _need(self.query.callers.length_builtin(self.file,self.unit.node))
        return children(args)[0]

    def test(self, node, depth=0):
        node = _unwrap(node)
        if node.type in ("binary_expression","comparison_operator"):
            seq = parts(node)
            if len(seq)==3:
                left,right = _unwrap(seq[0]),_unwrap(seq[2])
                op = seq[1].type
                if left.type in _LITERAL:
                    left,right,op = right,left,_REVERSE.get(op,op)
                if right.type in _LITERAL:
                    self.query.spend()
                    _need(depth<=16 and right.end_byte-right.start_byte<=2)
                    digits = right.text
                    _need(digits.isdigit() and (len(digits)==1 or digits[:1]!=b"0") and int(digits)<=16)
                    same = ("===","!==") if self.unit.lang in _ECMA else ("==","!=")
                    _need(op in same or op in _REVERSE)
                    n = int(digits) + (op in (">","<="))
                    kind = "length-eq" if op in same else "length-min"
                    answer = self.record(node,kind,self.argument(left),None,n)
                    return _ALL ^ answer if op in (same[1],"<","<=") else answer
        return super().test(node,depth)


def describe(lang, extra, notes):
    extra.update(lengthUnit=UNITS[lang])
    notes.append(NOTE)


def validate(fact, lang, tests):
    """Check every length block against one consistent width per input symbol."""
    linked = fact.get("conditions")=="linked" and any(t["op"] in ("length-eq","length-min") for t in tests)
    if fact.get("conditions") != "lengths" and not linked:
        return ("lengthUnit" not in fact and NOTE not in fact["assumptions"]
                and not any(t["op"] in ("length-eq","length-min") for t in tests))
    unit = fact.get("lengthUnit")
    if lang not in UNITS or unit != UNITS[lang] or NOTE not in fact["assumptions"]:
        return False
    proof = fact["proof"]
    start = len(proof["accepting"])
    blocks = []
    for test in tests:
        op = test["op"]
        end = start + test["size"] + 1 + int(op in ("eq","starts","length-eq"))
        if op in ("length-min","length-eq"):
            blocks.append((start,end))
        start = end
    for actions, widths in ((proof["generators"], range(1,COLUMNS[unit]+1)),
                            (proof["literals"], range(0,19))):
        for action in actions:
            if blocks and not any(all(action[i] == min(i+n, end-1)
                                  for a,end in blocks for i in range(a,end)) for n in widths):
                return False
    return True
