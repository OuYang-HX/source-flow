"""Initialization of direct local reads on normal, syntactic CFG paths.

Reaching definitions supply stable identities and candidate evidence. Their
unassigned sentinel conflates an absent binding with an implicit initial
value. Replay just the requested declaration over the CFG to separate them.
This describes storage at a read, not value validity or compiler acceptance.
"""
from __future__ import annotations

from collections import defaultdict, deque

from .ir import contains
from .predicates import declared, parts
from .structure import FUNCTIONS, position

_ECMA = {"javascript", "typescript", "tsx", "arkts"}
_ABSENT = {"python": "python-unbound", "c": "c-indeterminate", "cpp": "cpp-uninitialized",
           "java": "java-unassigned", "rust": "rust-unassigned"}
_SUPPORTED = _ECMA | _ABSENT.keys() | {"go"}
_EXCEPTION = {"exception", "throw", "catch", "uncaught", "finally"}
_EAGER = {"+", "-", "*", "/", "%", "==", "!=", "===", "!==", "is", "is not",
          "<", "<=", ">", ">=", "&", "|", "^", "<<", ">>", ">>>"}
_WRITTEN, _DEFAULT, _MISSING, _UNKNOWN = 1, 2, 4, 8
_MAX_WORK = 16_384
_MAX_DEPTH = 32


def _unknown(reasons):
    return dict(status="unknown", states=[], definitelyAssigned=None,
                definitelyInitialized=None, reasons=list(reasons))


def _classify(lang, state):
    if not state or state & _UNKNOWN:
        return _unknown(["unmodeled path to local read"])
    labels = []
    if state & _WRITTEN:
        labels.append("assigned")
    if state & _DEFAULT:
        labels.append("go-zero" if lang == "go" else "js-undefined")
    if state & _MISSING:
        if lang == "go":
            return _unknown(["missing Go declaration"])
        labels.append("js-tdz" if lang in _ECMA else _ABSENT[lang])
    status = {_WRITTEN: "assigned", _DEFAULT: "implicit", _MISSING: "unassigned"}.get(state, "mixed")
    return dict(status=status, states=labels, definitelyAssigned=state == _WRITTEN,
                definitelyInitialized=not state & _MISSING, reasons=[])


def _direct(ins, name):
    """Exclude optional, unevaluated and indirect operands from read claims."""
    a = ins.action
    if a.compound and a.target == name:
        return True  # Even a logical update first reads its left operand.
    if (ins.conditional or a.kind not in {"bind", "invalidate", "return", "test", "expr"}
            or a.value is None or not contains(a.value, name)):
        return False
    for _ in range(_MAX_DEPTH):
        if name == a.value:
            return True
        parent = name.parent
        if not parent or parent.child_count > 16:
            return False
        if parent.type in {"binary_expression", "binary_operator", "comparison_operator", "boolean_operator"}:
            children = parts(parent)
            if len(children) != 3:
                return False
            short = children[1].type in {"&&", "||", "??", "and", "or"}
            if children[1].type not in _EAGER and not (short and name == children[0]):
                return False
        elif parent.type in {"unary_expression", "unary_operator", "not_operator"}:
            children = parts(parent)
            if len(children) != 2 or children[0].type not in {"+", "-", "!", "not", "~"}:
                return False
        elif parent.type not in {"condition_clause", "expression_list", "parenthesized_expression"}:
            return False
        name = parent
    return False


def _storage(ir, slot):
    lang = ir.lang
    if lang in {"c", "cpp", "rust"}:
        kind = declared(slot, lang)
        scalar = kind in {"integer", "boolean", "float"}
        if kind == "infer":
            value = slot.parent.child_by_field_name("value")
            scalar = value and value.type in {"number_literal", "integer_literal", "float_literal", "boolean_literal"}
        if not scalar:
            raise ValueError("unproven automatic scalar storage")
    if slot in ir.params:
        result = ir.node.child_by_field_name("result")
        if lang == "go" and result and contains(result, slot):
            return "result", _DEFAULT
        return "parameter", _WRITTEN
    if lang in _ECMA:
        parent = slot.parent
        if parent.type == "variable_declarator":
            declaration = parent.parent
            if declaration.type == "variable_declaration":
                return "var", _DEFAULT
            keyword = declaration.child_by_field_name("kind")
            if keyword and keyword.type in {"let", "const"}:
                return keyword.type, _MISSING
        raise ValueError("unsupported ECMAScript binding")
    return "local", _MISSING


def _write(lang, storage, ins, state):
    a = ins.action
    if a.kind in {"iterate", "catch"}:
        return _WRITTEN
    declaration = ins.slot == a.target
    if storage in {"let", "const"} and not declaration and (storage == "const" or state & _MISSING):
        return _UNKNOWN
    if ins.conditional:
        # Only the implicit undefined state carries a known value. Either
        # outcome on an already written binding leaves it explicitly written.
        parent = a.target.parent
        while parent and parent.type == "parenthesized_expression":
            parent = parent.parent
        op = parent and parent.child_by_field_name("operator")
        if lang not in _ECMA or not op or op.type not in {"&&=", "||=", "??="}:
            return _UNKNOWN
        return state if op.type == "&&=" else _WRITTEN
    if a.compound or a.value is not None:
        return _WRITTEN
    if storage == "var":
        return state  # A hoisted declaration without an initializer is a no-op.
    if storage == "const" or lang == "python":
        return _UNKNOWN
    return _DEFAULT if lang == "go" or storage == "let" else _MISSING


def _uncertain_read(lang, slot, name):
    """Can an apparently missing definition invalidate later statements?"""
    if lang == "go":
        return False
    if lang not in _ECMA:
        return True
    decl = slot.parent
    if decl.type != "variable_declarator":
        return True
    statement = decl.parent
    if statement.type == "variable_declaration":
        return False  # var is initialized on entry.
    # A previous let in an ordinary statement list has been initialized.
    # A switch dispatch, in contrast, can enter past a lexical declaration.
    return not (statement.parent.type == "statement_block" and decl.end_byte <= name.start_byte)


class Initialization:
    """One sparse event index. Each queried declaration is solved at most once."""

    def __init__(self, unit):
        self.reaching = unit.reaching
        self.ir = ir = self.reaching.ir
        self.reasons = list(self.reaching.reasons)
        if ir.node.type not in FUNCTIONS or ir.lang not in _SUPPORTED:
            self.reasons.append("requires a supported function scope")
        if self.reasons:
            return
        self.slots = list(ir.slots)
        self.results = {}
        self.events = defaultdict(list)
        self.uncertain = {}
        locations = {(u["block"], name): u for u, name in
                     zip(self.reaching.uses, self.reaching.use_nodes, strict=True)}
        for block, code in enumerate(ir.code):
            for index, ins in enumerate(code):
                target = ir.slots.get(ins.slot)
                reads = defaultdict(list)
                suspect = False
                for name in ins.reads:
                    use = locations.get((block, name))
                    if use is None:  # No use IDs are allocated in disconnected blocks.
                        continue
                    direct = _direct(ins, name)
                    reads[use["slot"]].append((use["id"], direct))
                    if use["mayBeUnassigned"] and _uncertain_read(ir.lang, self.slots[use["slot"]], name):
                        self.uncertain.setdefault(block, index)
                    if use["slot"] != target and ir.lang in _ABSENT and not direct:
                        suspect = True
                if target is not None:
                    reads.setdefault(target, [])
                for slot, uses in reads.items():
                    self.events[slot, block].append((index, ins if slot == target else None, uses, suspect))

    def _solve(self, index):
        """Union origins on entry. An unknown predecessor invalidates a proof.

        The worklist only grows the incoming bit sets. Reads observe the
        pre-state of their own instruction, including compound assignments.
        """
        ir = self.ir
        storage, initial = _storage(ir, self.slots[index])
        incoming = [0] * len(ir.code)
        incoming[0] = initial
        queue, pending = deque([0]), {0}
        found, unsupported = {}, set()
        work = _MAX_WORK
        while queue:
            b = queue.popleft()
            pending.remove(b)
            state = incoming[b]
            work -= 1 + len(ir.succ[b])
            cutoff = self.uncertain.get(b)
            for i, write, uses, suspect in self.events.get((index, b), ()):
                work -= 1 + len(uses)
                if cutoff is not None and i > cutoff:
                    state = _UNKNOWN
                for uid, direct in uses:
                    found[uid] = state
                    if not direct:
                        unsupported.add(uid)
                if state & _UNKNOWN or uses and (state & _MISSING or any(not ok for _, ok in uses)):
                    # A failing read, move, or potential reference argument
                    # cannot establish initialization at a subsequent read.
                    state = _UNKNOWN
                elif write is not None:
                    state = _UNKNOWN if suspect else _write(ir.lang, storage, write, state)
            if work < 0:
                raise ValueError("initialization propagation limit exceeded")
            if cutoff is not None:
                # The read itself still has a pre-state. Do not infer a
                # successful copy to another slot after it may have failed.
                state = _UNKNOWN
            for dst, label in ir.succ[b]:
                edge = _UNKNOWN if label in _EXCEPTION else state
                merged = incoming[dst] | edge
                if merged != incoming[dst]:
                    incoming[dst] = merged
                    if dst not in pending:
                        pending.add(dst)
                        queue.append(dst)
        return {uid: (_unknown(["conditional or unsupported read"]) if uid in unsupported
                      else _classify(ir.lang, state)) for uid, state in found.items()}

    def _row(self, use):
        slot = use["slot"]
        if slot not in self.results:
            try:
                self.results[slot] = self._solve(slot)
            except ValueError as exc:
                self.results[slot] = str(exc)
        rows = self.results[slot]
        if isinstance(rows, str):
            result = _unknown([rows])
        elif use["id"] not in rows:
            result = _unknown(["missing control-flow evidence"])
        else:
            result = rows[use["id"]]
        item = {key: use[key] for key in ("id", "block", "slot", "line", "byteOffset", "definitions")}
        return dict(item, declaration=position(self.slots[slot]), **result)

    def describe(self, node):
        reasons, rows = set(self.reasons), []
        if not reasons:
            for use, name in zip(self.reaching.uses, self.reaching.use_nodes, strict=True):
                if contains(node, name):
                    row = self._row(use)
                    rows.append(row)
                    reasons.update(row["reasons"])
            if not rows:
                reasons.add("no selected reachable local read")
        result = dict(kind="local-initialization", complete=not reasons, reasons=sorted(reasons),
                      selectedUses=[row["id"] for row in rows], uses=rows)
        if not rows:
            result.update(_unknown(sorted(reasons)))
        elif len(rows) == 1:
            for key in ("status", "states", "definitelyAssigned", "definitelyInitialized"):
                result[key] = rows[0][key]
        return result
