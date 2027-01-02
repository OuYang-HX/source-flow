"""Compare the operator's value with a declared, structural equality contract."""
from .alias_state import Limit
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved
from .event_order import _Unknown
from .model import children
from .name_checks import _ECMA
from .object_sharing import _bounded, _need, snapshot
from .predicates import parts
from .shape_schema import digest
from .sharing_program import Ordinal, prepare
from .structure import FUNCTIONS, enclosing, position

_NOTES = [
    "the chosen equality is explicit, no inference of programmer intent",
    "ordinary built-in arrays or lists with acyclic, ordered integer contents",
    "compare operand values after both operands have been evaluated, no hidden effects",
    "content equality ignores repeated references and compares each position recursively",
]


def notes(f):
    if any("fields" in obj for obj in f["objects"]):
        return [*_NOTES, "plain data records compare by key and value regardless of field order"]
    return _NOTES[:]


def bind(obj):
    from .contracts import _require, _shape
    _shape(obj, "expect", "helpers")
    _require(obj["expect"] in ("contents", "identity") and obj["helpers"] in ("locals", "snapshot"),
             "expected content or identity semantics with local or snapshot helpers")
    return dict(obj)


def unknown(reason):
    return dict(kind="object-comparison", status="unsupported", complete=False,
                comparison="unknown", reasons=[reason], assumptions=[])


def _operator(lang, op):
    allowed = (("is", "is not", "==", "!=") if lang == "python" else
               ("==", "!=") if lang == "java" else
               ("==", "!=", "===", "!==") if lang in _ECMA else ())
    _need(op in allowed, "expected an ordinary array equality or inequality")
    model = "contents" if lang == "python" and op in ("==", "!=") else "identity"
    return model, op in ("is not", "!=", "!==")


def _observation(node, lang):
    _need(node.type == ("comparison_operator" if lang == "python" else "binary_expression"))
    items = parts(node)
    _need(len(items) == 3 and items[0].is_named and items[2].is_named)
    left, sign, right = items
    _operator(lang, sign.type)
    outer = node
    for _ in range(24):
        parent = outer.parent
        _need(parent)
        if parent.type != "parenthesized_expression" or children(parent) != [outer]:
            break
        outer = parent
    stmt = outer.parent
    _need(stmt and ((stmt.type == "return_statement" and children(stmt) == [outer])
                    or (stmt.type == "if_statement" and stmt.child_by_field_name("condition") == outer)),
          "expected the complete return value or if condition")
    return stmt, (left, right), sign.type, position(sign)


class Contents:
    """Intern rows bottom up so shared and duplicated subrows compare alike."""
    def __init__(self, vm):
        self.vm = vm
        self.active, self.memo, self.classes = set(), {}, {}

    def key(self, value):
        if isinstance(value, Ordinal):
            self.vm.used.update(value.leaves)
            return "number", value.value
        _need(value in self.vm.sizes, "expected closed small integer elements")
        _need(value not in self.active, "cyclic content comparison")
        if value not in self.memo:
            self.active.add(value)
            if value in self.vm.fields:
                from .sharing_fields import members
                record = members(self.vm, value)
                kind = "record"
                items = tuple((k, self.key(record[k])) for k in sorted(record))
            else:
                kind = "array"
                items = tuple(self.key(x) for x in self.vm.elements(value))
            self.active.remove(value)
            self.memo[value] = (kind, self.classes.setdefault((kind, items), len(self.classes)))
        return self.memo[value]

    def difference(self, left, right):
        path = []
        while self.key(left) != self.key(right):
            if isinstance(left, Ordinal) or isinstance(right, Ordinal):
                both = isinstance(left, Ordinal) and isinstance(right, Ordinal)
                return dict(path=path, reason="element" if both else "shape")
            if (left in self.vm.fields) != (right in self.vm.fields):
                return dict(path=path, reason="shape")
            if left in self.vm.fields:
                from .sharing_fields import members
                a, b = members(self.vm, left), members(self.vm, right)
                for key in sorted(a.keys() | b.keys()):
                    child = dict(field=key)
                    if key not in a or key not in b:
                        return dict(path=path + [child], reason="missing-field")
                    if self.key(a[key]) != self.key(b[key]):
                        path.append(child)
                        left, right = a[key], b[key]
                        break
                continue
            a, b = self.vm.elements(left), self.vm.elements(right)
            for i, (x, y) in enumerate(zip(a, b)):
                if self.key(x) != self.key(y):
                    path.append(i)
                    left, right = x, y
                    break
            else:
                return dict(path=path + [min(len(a), len(b))], reason="length")
        return None


def replay(f, lang, file, policy, *, redact=False):
    from .review_sharing import _point
    model, negated = _operator(lang, f["operator"])
    vm, outer, args = prepare(f, lang, file, mode=policy["helpers"], infix=True)
    _need(len(args) == 2 and all(v in vm.sizes for v in args), "expected two closed arrays")
    left, right = args
    sign = f["operatorSite"]
    _need(_point(sign, file))
    a, b = [site["byteOffset"] for site in outer.body["sites"]]
    s, site = sign["byteOffset"], f["site"]["byteOffset"]
    _need(site["start"] == a["start"] and a["end"] <= s["start"] < s["end"] <= b["start"]
          and site["end"] == b["end"] and s["end"]-s["start"] >= len(f["operator"]))
    proof = snapshot(vm.heap, left, right, vm.sizes, vm.records)
    difference = Contents(vm).difference(left, right)
    if redact:
        vm.redact(outer.body)
    same = dict(identity=left == right, contents=difference is None)
    actual = same[model] != negated
    expected = same[policy["expect"]] != negated
    return dict(**proof, calls=vm.calls, semantics=model, identityEqual=same["identity"],
                contentsEqual=same["contents"], actual=actual, expected=expected,
                firstDifference=difference, comparison="present" if actual != expected else "absent")


def describe(view, file, node, lang, *, contract):
    from .sharing_lower import prefix_program
    try:
        fn = enclosing(node)
        _need(fn and fn.type in FUNCTIONS and not fn.has_error)
        _bounded(fn.descendant_count <= 4096)
        stmt, exprs, op, sign = _observation(node, lang)
        root = prefix_program(view, file, lang, fn, stmt, exprs, contract["helpers"])
        result = dict(kind="object-comparison", status="solved", complete=True, reasons=[],
                      site=position(node), operator=op, operatorSite=sign, scope=position(fn),
                      policy=contract, assumptions=_NOTES[:], helperTrace=root.data)
        result.update(replay(result, lang, file, contract, redact=True))
        result["assumptions"] = notes(result)
        result["evidenceTag"] = digest(result)
        return result
    except (Exhausted, Limit, IndexLimit, RecursionError):
        return dict(unknown("object comparison limit exceeded"), status="exhausted")
    except (Unsupported, Unresolved, _Unknown) as exc:
        return unknown(str(exc) or "unsupported object equality")


def check(f, side, path):
    from .review_sharing import _inside, _point
    if f.get("comparison") == "present":
        return "equality-witness", None
    try:
        policy = bind(f["policy"])
        site = f["site"]
        _need(_point(site, path) and site["byteOffset"] == side["byteOffset"] and site["line"] == side["line"]
              and _point(f["scope"], path) and _inside(site, f["scope"]) and f["assumptions"] == notes(f)
              and f["evidenceTag"] == digest({k:v for k,v in f.items() if k != "evidenceTag"}))
        result = replay(f, side["language"], path, policy)
        _need(result["comparison"] == "absent" and digest(result) == digest({k:f[k] for k in result}))
        return None, (policy, f["operator"])
    except (KeyError, IndexError, AttributeError, TypeError, ValueError, Limit, RecursionError):
        return "unverified", None


def brief(f, info):
    info.update(conditional=True, comparison=f["comparison"], operator=f["operator"],
                semantics=f["semantics"], expect=f["policy"]["expect"], actual=f["actual"],
                expected=f["expected"], relation=f["relation"], contentsEqual=f["contentsEqual"],
                identityEqual=f["identityEqual"], firstDifference=f["firstDifference"],
                helperCount=len(f["calls"]))
