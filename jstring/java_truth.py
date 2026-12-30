"""Truth of a closed Java expression when evaluated, independent of reachability."""
from collections import OrderedDict

from .decision_errors import Exhausted
from .finite_integers import IntScalars
from .guard_values import UnmodeledCondition, expect
from .local_assertions import _bound
from .model import children
from .structure import position

_WORK = 4096
_MAX_SOLVED = 128


class _Closed(IntScalars):
    """One Boolean result. Never consult a member, local binding or caller."""

    def __init__(self, file):
        # Reuse only the scalar expression tables. Constructing a member
        # interpreter would force an IR and an irrelevant class environment.
        self.lang, self.file = "java", file
        self.max_depth, self.remaining = 24, _WORK
        self.proof, self.slots, self.literals = {}, {}, {}
        self.unary_nodes, self.c_bool = {}, None
        self._value_tables()

    def _check(self, expr, scope, stack, depth):
        expect(expr.type not in {"identifier", "field_access"}, "expected a closed expression")
        if expr.type == "method_invocation":
            self.spend()
            _bound(depth <= self.max_depth and expr.child_count <= 16, "String observation limit")
            obj = expr.child_by_field_name("object")
            name = expr.child_by_field_name("name")
            args = expr.child_by_field_name("arguments")
            expect(obj and name and args and children(expr) == [obj, name, args] and not children(args)
                   and name.text in {b"length", b"isEmpty"} and self._check(obj, scope, stack, depth+1) is str,
                   "expected a closed String observation")
            self.note("checked String observation", expr)
            return int if name.text == b"length" else bool
        return super()._check(expr, scope, stack, depth)

    def solve(self, node):
        expect(self._check(node, {}, (), 0) is bool, "expected a Java boolean expression")
        values = self.evaluate(node, {}, 1)
        if values == {(bool, True): 1}:
            return "always-true"
        if values == {(bool, False): 1}:
            return "always-false"
        raise ValueError("expected exactly one Boolean result from a closed expression")


def describe(ev, file, node, lang):
    answer = dict(kind="expression-truth", domain="closed-java32", **position(node),
                  assumptions=["valid Java SE 21 expression and ordinary evaluation",
                               "java.lang.String, UTF-16 code units and 32-bit int",
                               "only if evaluated, no conclusion about reachability"])
    query = _Closed(file)
    try:
        expect(lang == "java" and node and not node.has_error, "expected a Java expression")
        root = ev.root_of(file)
        expect(root and not root.has_error, "expected complete Java syntax")
        _bound(root.end_byte <= 262144 and node.end_byte - node.start_byte <= 8192
               and node.descendant_count <= 1024, "Java expression size limit exceeded")
        # Tree-sitter parses the original bytes. A Unicode escape outside
        # the selected span can change comment or token boundaries in Java.
        expect(b"\\u" not in root.text, "Unicode preprocessing is outside this domain")
        # updated() creates a fresh evaluator even when it shares a syntax tree.
        # Keep only successful proofs, never an interpreter or a public answer.
        cache = getattr(ev, "_closed_java_truth", None)
        key = file, node, _WORK
        saved = cache.get(key) if cache is not None else None
        if saved is None:
            verdict = query.solve(node)
    except (Exhausted, RecursionError) as error:
        state = "exhausted"
        why = str(error) or "expression nesting limit exceeded"
    except UnmodeledCondition as error:
        state = "unsupported"
        why = str(error) or "unsupported closed expression"
    else:
        if saved is None:
            steps = _WORK - query.remaining
            evidence = list(query.proof.values())
            if cache is None:
                cache = ev._closed_java_truth = OrderedDict()
            cache[key] = verdict, steps, tuple(query.proof)
            if len(cache) > _MAX_SOLVED:
                cache.popitem(last=False)
        else:
            verdict, steps, sites = saved
            evidence = [dict(file=file, role=role, **position(site)) for role, site in sites]
        return dict(answer, complete=True, status="solved", verdict=verdict, reasons=[],
                    evidence=evidence, steps=steps)
    return dict(answer, complete=False, status=state, verdict="unknown", reasons=[why],
                evidence=[], steps=_WORK-query.remaining)
