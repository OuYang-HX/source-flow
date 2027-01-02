"""Independent, on-demand analyses of selected Tree-sitter syntax nodes."""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable, Mapping
from functools import cached_property, partial

from tree_sitter import Node

from .engine import Evaluator
from .observation_names import OBSERVATIONS
from .decision_errors import Exhausted, RetryIndividually, is_strict, legacy_failure, probe_strings
from .decisions import Decision, Request, decide_many
from .languages import analysis_group
from .liveness import liveness
from .review_scope import ScopeIndex
from .structure import FUNCTIONS, CallIndex, enclosing, position, syntax

STRUCTURAL = ("syntax", "symbols", "control", "flow", "calls")
DEFAULT_FACTS = (*STRUCTURAL, "value")
# Keep the published 'all' review bundle stable. A query for a cast or for
# architecture has no meaningful result at many ordinary expressions. Any
# incomplete requested fact intentionally retains the whole item for review.
STANDARD = (*DEFAULT_FACTS, "interproc", "parameters", "aliases", "ir", "reaching",
            "dominance", "types", "state", "constraints", "reachability")
_ADDITIONAL = ("api_contracts", "boxing", "comparison_methods", "discarded",
               "invocations", "call_totals", "path_counts", "serial_fields", "sql_indexes",
               "number_formats", "array_ownership", "declared_truth", "data_models", "record_comparison",
               "argument_origins", "sql_projection", "sql_lineage", "sql_output_segments", "comparands", "binding_paths", "event_order",
               "copy_members", "text_comparison", "return_origins", "call_binding", "size_measure",
               "object_paths", "event_protocol", "declaration_binding", "exception_routes",
               "assertion_paths", "local_assertions", "finite_assertions", "module_bindings", "int_summaries",
               "completion_order",
               "guarded_events", "event_balance", "native_updates", "go_updates",
               "number_bits", "finite_influence", "input_contexts", "argument_slots",
               "class_state", "assignment_pairs", "named_inputs", "local_uses", "switch_routes",
               "copy_policy", "destructor_dispatch", "serialization_methods", "doc_bindings",
               "projection_names", "local_slots", "predicate_table", "sql_predicate", "storage_values",
               "interleavings", "alias_events", "byte_order", "boolean_outcomes",
               "query_outline", "object_relations", "guard_effects", "type_partitions", "field_mapping",
               "source_complexity", "routine_profile", "receiver_identity", "call_contexts", *OBSERVATIONS)
_INTEGER_FACTS = {"integer_state": "state", "integer_constraints": "constraints"}
_PARTITION_FACTS = {"partition_state": "state", "partition_constraints": "constraints"}
_RESOLVER_ONLY = frozenset({"arity", "call_binding", "declaration_binding"})
SPECIALIZED = ("obligations", "dependencies", "relations", "initialization", "conversions",
               "identities", "slice", "shifts", "quotients", "loops", "callers", "guards", "binding", "arity",
               "sql_logic", "contexts", "representation", "iterations", "uses", "arguments", "promotions",
               "use_paths", "truth", "shift_operands", "text_units", "extensions", *_ADDITIONAL, *_INTEGER_FACTS,
               *_PARTITION_FACTS, "allocation_contexts", "inferred_constraints", "receiver_constraints", "scoped_symbols",
               "argument_sources", "correlated_constraints", "input_transfer", "transfer_graph",
               "stable_constraints", "loop_work", "sequence_state")
_LOCAL_QUERIES = {"conversions", "shifts", "quotients", "loops", "guards", "sql_logic",
                  "representation", "iterations", "uses", "arguments", "promotions", "use_paths", "truth",
                  "shift_operands", "text_units", "extensions", *_ADDITIONAL}
_OPERATORS = {"shifts": frozenset({"<<", ">>", ">>>"}), "quotients": frozenset({"/", "//", "%"}),
              "shift_operands": frozenset({"<<", ">>", ">>>", "<<=", ">>="})}
FACTS = (*STANDARD, *SPECIALIZED)
EXTENDED = FACTS[len(DEFAULT_FACTS):]
FACTS_HELP = ("all (standard bundle), full (also specialized), or comma-separated "
              + ",".join(FACTS))


def select_facts(facts: str | Iterable[str]) -> tuple[str, ...]:
    if facts == "all":
        return STANDARD
    if facts == "full":
        return FACTS
    if isinstance(facts, str):
        facts = facts.split(",")
    names = tuple(dict.fromkeys(facts))
    if not names or any(name not in FACTS for name in names):
        raise ValueError("choose all or comma-separated facts from " + ", ".join(FACTS) + ", or use full")
    return names


def _incomplete(facts, reason):
    result = {key: {"complete": False, "reasons": [reason]} for key in facts}
    if "routine_profile" in result:
        from .routine_profile import unknown
        result["routine_profile"] = unknown(reason)
    if "boolean_outcomes" in result:
        from .boolean_outcomes import unknown
        result["boolean_outcomes"] = unknown(reason)
    if "input_transfer" in result:
        result["input_transfer"].update(kind="input-transfer", status="unsupported", comparison="unknown",
                                        routes=[], assumptions=[])
    if "transfer_graph" in result:
        result["transfer_graph"].update(kind="transfer-graph", status="unsupported", comparison="unknown",
                                        nodes=[], assumptions=[])
    if "argument_policy" in result:
        from .argument_policy import unknown
        result["argument_policy"] = unknown(reason)
    if "argument_dependency" in result:
        from .argument_dependency import unknown
        result["argument_dependency"] = unknown(reason)
    if "object_sharing" in result:
        from .object_sharing import unknown
        result["object_sharing"] = unknown(reason)
    if "return_region" in result:
        from .return_region import unknown
        result["return_region"] = unknown(reason)
    if "loop_progress" in result:
        from .loop_progress import unknown
        result["loop_progress"] = unknown(reason)
    if "value_schema" in result:
        from .value_schema import unknown
        result["value_schema"] = unknown(reason)
    if "guarded_range" in result:
        from .guarded_range import unknown
        result["guarded_range"] = unknown(reason)
    if "condition_state" in result:
        from .condition_state import unknown
        result["condition_state"] = unknown(reason)
    if "integer_contract" in result:
        from .integer_contract import unknown
        result["integer_contract"] = unknown(reason)
    if "result_use" in result:
        from .result_use import unknown
        result["result_use"] = unknown(reason)
    if "definition_use" in result:
        from .definition_use import unknown
        result["definition_use"] = unknown(reason)
    if "evaluation_gate" in result:
        from .evaluation_gate import unknown
        result["evaluation_gate"] = unknown(reason)
    if "expression_reuse" in result:
        from .expression_reuse import unknown
        result["expression_reuse"] = unknown(reason)
    if "argument_uniqueness" in result:
        from .argument_uniqueness import unknown
        result["argument_uniqueness"] = unknown(reason)
    if "local_scope" in result:
        from .local_scope import unknown
        result["local_scope"] = unknown(reason)
    if "switch_dispatch" in result:
        from .switch_dispatch import unknown
        result["switch_dispatch"] = unknown(reason)
    if "handler_response" in result:
        from .handler_response import unknown
        result["handler_response"] = unknown(reason)
    if "object_writes" in result:
        from .object_writes import unknown
        result["object_writes"] = unknown(reason)
    if "object_comparison" in result:
        from .object_comparison import unknown
        result["object_comparison"] = unknown(reason)
    if "exception_declaration" in result:
        from .exception_declaration import unknown
        result["exception_declaration"] = unknown(reason)
    if "optional_value" in result:
        from .optional_value import unknown
        result["optional_value"] = unknown(reason)
    if "definite_assignment" in result:
        from .definite_assignment import unknown
        result["definite_assignment"] = unknown(reason)
    if "text_window" in result:
        from .text_window import unknown
        result["text_window"] = unknown(reason)
    if "pointer_origin" in result:
        from .pointer_origin import unknown
        result["pointer_origin"] = unknown(reason)
    if "boolean_contract" in result:
        from .boolean_contract import unknown
        result["boolean_contract"] = unknown(reason)
    if "sequence_boundary" in result:
        from .sequence_boundary import unknown
        result["sequence_boundary"] = unknown(reason)
    if "object_contract" in result:
        from .object_contract import unknown
        result["object_contract"] = unknown(reason)
    if "class_hierarchy" in result:
        from .class_hierarchy import unknown
        result["class_hierarchy"] = unknown(reason)
    if "call_progress" in result:
        from .call_progress import unknown
        result["call_progress"] = unknown(reason)
    if "event_requirement" in result:
        from .event_requirement import unknown
        result["event_requirement"] = unknown(reason)
    if "monitor_scope" in result:
        from .monitor_scope import unknown
        result["monitor_scope"] = unknown(reason)
    if "member_policy" in result:
        from .member_policy import unknown
        result["member_policy"] = unknown(reason)
    if "argument_transfer" in result:
        from .argument_transfer import unknown
        result["argument_transfer"] = unknown(reason)
    if "argument_language" in result:
        from .argument_language import unknown
        result["argument_language"] = unknown(reason)
    if "argument_relation" in result:
        from .argument_relation import unknown
        result["argument_relation"] = unknown(reason)
    if "call_totals" in result:
        result["call_totals"].update(status="unknown", comparison="unknown", evidence=[], assumptions=[])
    return result


def _compatible(initial: Node, lang: str, result: dict, c_bool=None) -> bool:
    """Do not transfer a value through an unmodeled declaration conversion."""
    kind = result["kind"]
    if kind not in {"integer", "boolean", "null", "string"}:
        return False
    if lang in {"python", "javascript", "typescript", "tsx", "arkts"}:
        return True
    declaration = initial.parent
    if declaration is None:
        return False
    if lang in {"java", "c", "cpp"}:
        if declaration.type not in {"variable_declarator", "init_declarator"}:
            return False
        if lang in {"c", "cpp"}:
            name = declaration.child_by_field_name("declarator")
            if not name or name.type != "identifier":
                return False
        declaration = declaration.parent
    if lang == "go" and declaration.type == "expression_list":
        declaration = declaration.parent
    if not declaration:
        return False
    hint = declaration.child_by_field_name("type")
    if hint is None:
        return lang in {"go", "rust"}
    if hint.end_byte - hint.start_byte > 32:
        return False
    token = hint.text.decode()
    if lang == "c" and token in {"bool", "_Bool", "boolean"}:
        from .predicates import declared
        return kind == "boolean" and declared(name, lang, c_bool=c_bool) == "boolean"
    if token in {"var", "auto"}:
        return lang in {"java", "cpp"}
    if kind == "integer":
        return token in {"int", "i32"} and -(2**31) <= result["value"] < 2**31
    return (kind == "boolean" and token in {"boolean", "bool", "_Bool"}
            or kind == "string" and token in {"String", "string"})


class _Unit:
    def __init__(self, node: Node, lang: str):
        self.node, self.lang = node, lang
        self._bindings = self._cfg = self._flow = self._calls = None

    @property
    def bindings(self):
        if self._bindings is None:
            from .bindings import Bindings
            self._bindings = Bindings(self.node, self.lang)
        return self._bindings

    @property
    def cfg(self):
        if self._cfg is None:
            from .control import ControlFlow
            self._cfg = ControlFlow(self.node, self.lang)
        return self._cfg

    @cached_property
    def deep_cfg(self):
        from .control_plus import ExtendedGraph
        return ExtendedGraph(self.node, self.lang)

    @cached_property
    def ir(self):
        from .ir import Instructions
        return Instructions(self)

    @cached_property
    def reaching(self):
        from .reaching import Reaching
        return Reaching(self.ir)

    @cached_property
    def component_alias(self):
        # This scope belongs to one immutable function. Reuse a single bit,
        # never a mutable graph, an inferred type, a selector or a budget.
        from .local_components import _isolated
        return _isolated(self.node, self.lang)

    @cached_property
    def data_slice(self):
        from .slice import Slice
        return Slice(self)

    @cached_property
    def read_obligations(self):
        from .read_obligations import ReadObligations
        return ReadObligations(self.reaching)

    @cached_property
    def relations(self):
        from .relations import Relations
        return Relations(self)

    @cached_property
    def initialization(self):
        from .initialization import Initialization
        return Initialization(self)

    @cached_property
    def identities(self):
        from .identities import Identities
        return Identities(self)

    def flow(self, whole=None):
        if self._flow is None:
            # Only a report for this precise function contains every binding.
            # Reuse earlier work in this request, without requesting any fact
            # ahead of its turn or retaining another report on the unit.
            symbols = whole.get("symbols") if whole is not None else None
            graph = whole.get("control") if whole is not None else None
            if symbols is None:
                symbols = self.bindings.describe(self.node)
            if graph is None:
                graph = self.cfg.describe(self.node)
            self._flow = liveness(symbols, graph)
        return self._flow

    def calls(self, index):
        if self._calls is None:
            self._calls = index.describe(self.node, self.lang)
        return self._calls

    def value(self, node: Node, c_bool=None) -> dict:
        from .scalar import scalar
        work = 1024
        computed = {}
        evidence = []

        def fold(expr, depth):
            nonlocal work
            if expr in computed:
                return computed[expr]
            if depth > 16 or work <= 0:
                raise (Exhausted if is_strict() else ValueError)("local value budget exceeded")
            # An identifier alone always needs a binding. Resolve it before
            # asking the scalar evaluator, including the unresolved case.
            result = None if expr.type == "identifier" else scalar(expr, self.lang, c_bool=c_bool)
            if result is None or not result["complete"]:
                stack = [expr]
                values = {}
                while stack:
                    name = stack.pop()
                    work -= 1
                    if work < len(stack) + name.named_child_count or name.child_count > 2048:
                        raise (Exhausted if is_strict() else ValueError)("local value budget exceeded")
                    if name.type != "identifier":
                        stack.extend(reversed(name.named_children))
                        continue
                    if name.end_byte - name.start_byte > 256:
                        continue
                    initial = self.bindings.initializer(name)
                    if initial is None or initial.end_byte > name.start_byte:
                        continue
                    value = fold(initial, depth + 1)
                    if value["complete"] and _compatible(initial, self.lang, value, c_bool):
                        evidence.append(position(initial))
                        # This is the whole expression. Its immutable primitive
                        # has already passed scalar limits for this language
                        # and the declaration conversion above. It never came
                        # from a caller's bindings.
                        if name == expr and not name.has_error and not name.is_missing and not name.child_count:
                            computed[expr] = value
                            return value
                        values[name.text.decode()] = value
                if values or result is None:
                    result = scalar(expr, self.lang, bindings=values, c_bool=c_bool)
            computed[expr] = result
            return result

        try:
            value = fold(node, 0)
            if len(evidence) > 64:
                raise (Exhausted if is_strict() else ValueError)("local value evidence limit exceeded")
            return dict(value, definitions=evidence)
        except ValueError as exc:
            return {"complete": False, "kind": "unknown", "reasons": [legacy_failure(exc)]}
        finally:
            # Break the recursive closure's link to its unit and expression cache.
            fold = None


class _UnitIndex:
    """Share a bounded set of units without retaining the owning Inspector."""

    def __init__(self):
        self.units = {}
        self._local = {}

    def reuse(self, previous, snapshot):
        """Transfer only materialized, file-local graph data for identical trees.

        A call index or specialized answer may depend on a different file.
        Do not copy it, the old unit, or any reference to its Inspector.
        Dormant data does not consume the new snapshot's query quota.
        """
        if not previous.units:
            return
        roots = set(snapshot._roots.values())
        available = 65_536
        for i, (node, unit) in enumerate(reversed(previous.units.items())):
            if i == 128:
                break
            if "ir" not in unit.__dict__ or node.descendant_count > available:
                continue
            root = node
            for _ in range(64):
                parent = root.parent
                if parent is None:
                    break
                root = parent
            if root not in roots:
                continue
            available -= node.descendant_count
            copy = _Unit(node, unit.lang)
            copy._bindings, copy._cfg = unit._bindings, unit._cfg
            for name in ("deep_cfg", "ir", "reaching"):
                if name in unit.__dict__:
                    copy.__dict__[name] = unit.__dict__[name]
            self._local[node] = copy

    def __call__(self, anchor: Node, lang: str) -> _Unit:
        if anchor not in self.units:
            if len(self.units) >= 2048:
                raise (Exhausted if is_strict() else ValueError)("analysis unit limit exceeded")
            shared = self._local.pop(anchor, None)
            self.units[anchor] = shared if shared is not None and shared.lang == lang else _Unit(anchor, lang)
        return self.units[anchor]


class _SnapshotScopes(ScopeIndex):
    """Keep immutable labels in this Inspector only, separate from review pairing."""

    def __init__(self):
        super().__init__()
        self._recent = OrderedDict()

    def describe(self, node: Node, lang: str):
        key = node, lang
        cached = self._recent.get(key)
        if cached is not None:
            self._recent.move_to_end(key)
            return cached
        scope = super().describe(node, lang)
        if len(self._recent) >= 512:
            self._recent.popitem(last=False)
        self._recent[key] = scope
        return scope


def _detach_evidence(items):
    """Copy plain source locations in one pass. Other shapes use the general copier."""
    result = []
    for item in items:
        if (type(item) is dict and len(item) == 4 and type(item.get("file")) is str
                and type(item.get("role")) is str and type(item.get("line")) is int
                and type(offset := item.get("byteOffset")) is dict and len(offset) == 2
                and type(offset.get("start")) is int and type(offset.get("end")) is int):
            point = item.copy()
            point["byteOffset"] = offset.copy()
            result.append(point)
        else:
            result.append(_detach(item))
    return result


def _detach(data):
    """Snapshot facts are JSON trees with immutable leaves. Copy their containers."""
    if type(data) is dict:
        # Source locations recur throughout symbol, call and value facts.
        # Only take the shortcut for this exact shape with primitive leaves.
        if (len(data) == 2 and type(data.get("line")) is int
                and type(span := data.get("byteOffset")) is dict and len(span) == 2
                and type(span.get("start")) is int and type(span.get("end")) is int):
            result = data.copy()
            result["byteOffset"] = span.copy()
            return result
        result = data.copy()
        for key, value in data.items():
            if type(value) is list:
                if not value:
                    result[key] = []
                elif key == "evidence":
                    result[key] = _detach_evidence(value)
                else:
                    result[key] = _detach(value)
            elif type(value) is dict:
                result[key] = _detach(value)
        return result
    if type(data) is list:
        return [_detach(v) if type(v) is dict or type(v) is list else v for v in data]
    return data


def _detach_flow(report):
    """Copy only the closed DataFlow report schema at the public boundary.

    State, constraints and reachability render flat scalar lists (e.g.
    value sets, block numbers, diagnostics) and a scalar interval. Their
    location records only nest byteOffset, including for branch evidence.
    Other analyzers can attach arbitrary nested facts and use _detach.
    """
    result = report.copy()
    for key, value in report.items():
        if key == "evidence":
            items = []
            for item in value:
                location = item.copy()
                location["byteOffset"] = item["byteOffset"].copy()
                items.append(location)
            result[key] = items
        elif type(value) is list or type(value) is dict:
            result[key] = value.copy()
    return result


_FLOW_FACTS = frozenset({"state", "constraints", "reachability", *_INTEGER_FACTS, *_PARTITION_FACTS,
                         "inferred_constraints", "receiver_constraints", "correlated_constraints", "stable_constraints"})


def _detach_visits(report):
    """Copy the fixed finite-assertion schema. Every published path is independent."""
    def point(source):
        item = source.copy()
        item["byteOffset"] = source["byteOffset"].copy()
        return item

    def witness(source):
        item = source.copy()
        item["arguments"] = source["arguments"].copy()
        item["path"] = [point(step) for step in source["path"]]
        return item

    def mode(source):
        item = source.copy()
        item["rows"] = {k: v.copy() for k, v in source["rows"].items()}
        item["counts"] = source["counts"].copy()
        item["visitCounts"] = source["visitCounts"].copy()
        item["failureRows"] = source["failureRows"].copy()
        item["witnesses"] = [witness(w) for w in source["witnesses"]]
        if source["laterFailureWitness"] is not None:
            item["laterFailureWitness"] = witness(source["laterFailureWitness"])
        return item

    result = point(report)
    result["parameters"] = [point(p) for p in report["parameters"]]
    result["evidence"] = [point(p) for p in report["evidence"]]
    if "boundClasses" in report:
        result["boundClasses"] = [point(p) for p in report["boundClasses"]]
    result["assumptions"] = report["assumptions"].copy()
    result["reasons"] = report["reasons"].copy()
    result["enabled"] = mode(report["enabled"])
    result["disabled"] = mode(report["disabled"])
    return result


def _detach_facts(data):
    return {name: _detach_flow(report) if name in _FLOW_FACTS
            else _detach_visits(report) if name == "finite_assertions" and report.get("complete")
            else _detach_contexts(report) if name in {"contexts", "allocation_contexts"} and "contexts" in report
            else _detach(report) for name, report in data.items()}


def _detach_contexts(report):
    """The only extra nested list in this closed schema contains direct calls."""
    result = _detach_flow(report)
    rows = result["contexts"]
    for i, original in enumerate(rows):
        row = rows[i] = original.copy()
        row["reasons"] = row["reasons"].copy()
        calls = row["calls"] = row["calls"].copy()
        for j, call in enumerate(calls):
            copied = calls[j] = call.copy()
            copied["byteOffset"] = call["byteOffset"].copy()
    return result


class _PackedRelations:
    """Keep larger JSON histories out of the 128-entry Python object cache."""

    limit = 64 * 1024
    entries = 4

    def __init__(self):
        self.items = OrderedDict()
        self.size = 0

    def get(self, token):
        import json
        raw = self.items.get(token)
        if raw is None:
            return None
        self.items.move_to_end(token)
        return json.loads(raw)

    def put(self, token, result):
        import json
        raw = json.dumps(result, separators=(",", ":"), allow_nan=False).encode()
        if len(raw)>self.limit:
            return
        self.size -= len(self.items.pop(token, b""))
        while self.size+len(raw)>self.limit or len(self.items)>=self.entries:
            self.size -= len(self.items.popitem(last=False)[1])
        self.items[token] = raw
        self.size += len(raw)


class Inspector:
    """One source snapshot. Reuse syntax, function indexes and CFGs across queries."""

    def __init__(self, sources: Mapping[str, str | bytes] | Evaluator, *,
                 languages: Mapping[str, str] | None = None, literal_endpoints: bool = False,
                 java_index: str | None = None, incremental_syntax: bool | None = None):
        if type(literal_endpoints) is not bool:
            raise ValueError("expected a boolean literal endpoint policy")
        if incremental_syntax is not None and type(incremental_syntax) is not bool:
            raise ValueError("expected a boolean incremental_syntax policy")
        self._literal_endpoints = literal_endpoints
        if isinstance(sources, Evaluator):
            if languages is not None:
                raise ValueError("languages already set on evaluator")
            if java_index is not None and java_index != sources.java_index:
                raise ValueError("java_index already set on evaluator")
            if incremental_syntax is not None and incremental_syntax != sources.incremental_syntax:
                raise ValueError("incremental_syntax already set on evaluator")
            self.evaluator = sources
        else:
            self.evaluator = Evaluator(sources, languages=languages, explain=True,
                                       java_index="syntax" if java_index is None else java_index,
                                       incremental_syntax=incremental_syntax is True)
        self._unit = _UnitIndex()
        self._calls = {}
        self._scopes = _SnapshotScopes()
        self._resolver = self._call_values = self._roles = self._aliases = self._dataflow = None
        self._dependencies = self._callers = self._scalar_callers = self._record_callers = self._array_callers = None
        self._contexts = self._allocation_contexts = self._argument_sources = None
        self._special = self._python = self._packed_relations = None
        self._projections = self._integer_flow = self._partition_flow = self._inferred_flow = None
        self._receiver_flow = self._correlated_flow = self._stable_flow = self._composed_flow = None
        self._piecewise_flow = None

    def updated(self, sources, *, languages=None) -> Inspector:
        view = Inspector(self.evaluator.updated(sources, languages=languages),
                         literal_endpoints=self._literal_endpoints)
        view._unit.reuse(self._unit, view.evaluator)
        return view

    def _returns(self, file: str, node: Node) -> dict:
        """Summarize written return expressions, not all possible runtime exits."""
        body = node.child_by_field_name("body")
        unknown = {"complete": False, "kind": "return-sites"}
        if body is None:
            return dict(unknown, reasons=["missing function body"])
        if body.descendant_count > 8192:
            return dict(unknown, reasons=["return scan limit exceeded"])
        expressions = []
        todo = [body]
        lang = self.evaluator.language_of(file)
        if node.type in {"lambda", "lambda_expression", "arrow_function", "closure_expression"} and body.type not in {
                "statement_block", "block"}:
            expressions.append(body)
            todo.clear()
        while todo:
            n = todo.pop()
            if n.type in FUNCTIONS:
                continue
            if n.type in {"return_statement", "return_expression"}:
                parts = [x for x in n.named_children if not x.is_extra]
                if not parts:
                    if lang == "go" and node.child_by_field_name("result") is not None:
                        return dict(unknown, reasons=["bare return of named results"])
                    continue
                if len(parts) != 1:
                    return dict(unknown, reasons=["multiple return values"])
                expr = parts[0]
                if expr.type == "expression_list":
                    if expr.named_child_count != 1:
                        return dict(unknown, reasons=["multiple return values"])
                    expr = expr.named_child(0)
                expressions.append(expr)
                if len(expressions) > 32:
                    return dict(unknown, reasons=["return site limit exceeded"])
            else:
                todo.extend(reversed(n.named_children))
        if lang == "rust" and body.type == "block":
            tail = next((n for n in reversed(body.named_children) if not n.is_extra), None)
            if tail and tail.type == "expression_statement":
                tail = (None if tail.children[-1].type == ";" or not tail.named_child_count
                        else tail.named_child(0))
            if tail and tail.type not in {"return_expression", "let_declaration", "empty_statement"}:
                expressions.append(tail)
                if len(expressions) > 32:
                    return dict(unknown, reasons=["return site limit exceeded"])
        if any(expr.type in FUNCTIONS for expr in expressions):
            return dict(unknown, reasons=["function-valued return"])
        values = self.facts_for(file, expressions, ("value",))
        sites, known = [], []
        for expr, data in zip(expressions, values, strict=True):
            item = data["value"]
            sites.append(dict(position(expr), **{k: v for k, v in item.items() if k != "value"}))
            if item["complete"]:
                known.append(item["value"])
        if len(known) != len(sites):
            return dict(unknown, reasons=["unresolved return expression"], sites=sites)
        return dict(complete=True, reasons=[], kind="return-sites", value=known, sites=sites)

    def _local_query(self, key, file, node, unit, *, assertion_options=None):
        if key == "sql_output_segments":
            from .sql_lineage import describe
            from .sql_segments import Segments
            return describe(self._dataflow, file, node, unit, query=Segments)
        if key == "sql_lineage":
            from .sql_lineage import describe
            return describe(self._dataflow, file, node, unit)
        if key in {"invocations", "sql_projection", "sql_predicate"} and is_strict():
            # An earlier legacy cache entry has no typed abstention cause.
            if key == "invocations":
                from .invocations import describe
            elif key == "sql_projection":
                from .sql_projection import describe
            else:
                from .sql_predicate import describe
            return describe(self._dataflow, file, node, unit)
        if key == "text_acceptance":
            from .text_acceptance import unknown
            return unknown("two acceptance conditions required")
        if key == "text_structure":
            from .text_structure import unknown
            return unknown("expected an explicit text grammar")
        if key == "input_influence":
            from .input_influence import unknown
            return unknown("expected an explicit input group and model")
        if key == "text_shape":
            from .text_shape import unknown
            return unknown("expected an explicit text shape")
        if key == "argument_policy":
            from .argument_policy import unknown
            return unknown("expected permissions for every output")
        if key == "argument_dependency":
            from .argument_dependency import unknown
            return unknown("expected a named entry and two positional masks")
        if key == "argument_transfer":
            from .argument_transfer import unknown
            return unknown("expected a destination and input mask")
        if key == "argument_language":
            from .argument_language import unknown
            return unknown("expected a text selection and automaton")
        if key == "argument_relation":
            from .argument_relation import unknown
            return unknown("expected an explicit positional relation and integer domain")
        if key == "return_region":
            from .return_region import unknown
            return unknown("expected a return model and integer input domain")
        if key == "loop_progress":
            from .loop_progress import unknown
            return unknown("expected an integer input interval and loop model")
        if key == "value_schema":
            from .value_schema import unknown
            return unknown("expected a call value contract")
        if key == "guarded_range":
            from .guarded_range import unknown
            return unknown("expected an integer range requirement")
        if key == "condition_state":
            from .condition_state import unknown
            return unknown("select an integer predicate with an explicit input interval")
        if key == "integer_contract":
            from .integer_contract import unknown
            return unknown("expected finite integer inputs and joint argument constraints")
        if key == "result_use":
            from .result_use import unknown
            return unknown("select one call and an explicit result checking requirement")
        if key == "definition_use":
            from .definition_use import unknown
            return unknown("select a local write and an explicit read requirement")
        if key == "evaluation_gate":
            from .evaluation_gate import unknown
            return unknown("select a Boolean read or call with an expected evaluation condition")
        if key == "expression_reuse":
            from .expression_reuse import unknown
            return unknown("select a pure integer expression to query stored results")
        if key == "argument_uniqueness":
            from .argument_uniqueness import unknown
            return unknown("expected an argument uniqueness contract")
        if key == "local_scope":
            from .local_scope import unknown
            return unknown("expected a local binding and a scope question")
        if key == "switch_dispatch":
            from .switch_dispatch import unknown
            return unknown("expected one whole switch with finite integer domains")
        if key == "handler_response":
            from .handler_response import unknown
            return unknown("expected an ordinary catch clause and a declared response action")
        if key == "object_writes":
            from .object_writes import unknown
            return unknown("expected an explicit write contract")
        if key == "object_comparison":
            from .object_comparison import unknown
            return unknown("expected an explicit object equality contract")
        if key == "exception_declaration":
            from .exception_declaration import unknown
            return unknown("expected a declaration property")
        if key == "optional_value":
            from .optional_value import unknown
            return unknown("expected a named optional result provider")
        if key == "definite_assignment":
            from .definite_assignment import unknown
            return unknown("expected an initialization requirement on an argument")
        if key == "text_window":
            from .text_window import unknown
            return unknown("expected an explicit text window requirement")
        if key == "pointer_origin":
            from .pointer_origin import unknown
            return unknown("expected a pointer provenance question")
        if key == "boolean_contract":
            from .boolean_contract import unknown
            return unknown("expected an explicit Boolean requirement")
        if key == "sequence_boundary":
            from .sequence_boundary import unknown
            return unknown("expected a sequence boundary contract")
        if key == "object_contract":
            from .object_contract import unknown
            return unknown("object values require an explicit argument contract")
        if key == "class_hierarchy":
            from .class_hierarchy import unknown
            return unknown("expected a class model and applicable threshold")
        if key == "call_progress":
            from .call_progress import unknown
            return unknown("expected a Boolean recursion contract")
        if key == "event_requirement":
            from .event_requirement import unknown
            return unknown("expected an explicit transition table")
        if key == "monitor_scope":
            from .monitor_scope import unknown
            return unknown("expected a monitor question")
        if key == "member_policy":
            from .member_policy import unknown
            return unknown("expected a field policy")
        if key == "object_sharing":
            from .object_sharing import unknown
            return unknown("expected a named mutable local and an observation")
        if key == "handle_state":
            return dict(kind="handle-state", complete=False, status="unsupported", comparison="unknown",
                        reasons=["expected explicit handle markers"], handles=[], events=[])
        if key == "call_contexts":
            return dict(kind="call-contexts", complete=False, status="unsupported", comparison="unknown",
                        reasons=["expected a direct call and explicit context entries"], evidence=[])
        if key == "receiver_identity":
            return dict(kind="receiver-identity", complete=False, reasons=["expected an explicit pointer model"])
        if key == "routine_profile":
            from .routine_profile import unknown
            return unknown("expected a routine profile group")
        if key == "source_complexity":
            return dict(kind="source-complexity", complete=False, reasons=["expected a metric and maximum"])
        if key == "call_totals":
            from .call_totals import unknown
            return unknown(file, node, "expected explicit call sites and maximum")
        if key == "boolean_outcomes":
            from .boolean_outcomes import unknown
            return unknown("expected explicit Boolean inputs")
        if key == "storage_values":
            from .storage_values import describe
            return describe(file, node, unit.lang)
        if key == "object_paths":
            from .object_paths import _snapshot
            return _snapshot(self._dataflow, file, node, unit)
        if key == "return_origins":
            # This query owns a weighted result cache, shared with its direct
            # API. Do not pin copies of large paths in a second LRU.
            from .return_origins import _snapshot
            return _snapshot(self._dataflow, file, node, unit)
        if self._special is None:
            self._special = OrderedDict()
        token = (key, file, node)
        if assertion_options is not None:
            # Immutable choices and snapshot-bound nodes only. Mutable request
            # dictionaries must never alias cached results for other options.
            token += assertion_options
        if token in self._special:
            self._special.move_to_end(token)
            return self._special[token]
        if key == "conversions":
            from .conversions import describe
        elif key == "extensions" and unit.lang in {"c", "cpp"}:
            from .portable_extensions import describe
        elif key == "extensions":
            from .extensions import project
            return project(node, self._local_query("conversions", file, node, unit))
        elif key == "shifts":
            from .shifts import describe
        elif key == "shift_operands":
            if unit.lang != "go":
                return self._local_query("shifts", file, node, unit)
            original = self._special.get(("shifts", file, node))
            if original is None:
                from .go_integers import refined as describe
            elif original["complete"]:
                return original
            else:
                from .go_integers import describe
        elif key == "text_units":
            from .units_of_text import describe
        elif key == "quotients":
            from .quotients import describe
        elif key == "loops":
            from .loops import describe
        elif key == "guards":
            from .guards import describe
        elif key == "truth":
            from .truth import describe
        elif key == "sql_logic":
            from .sql_logic import describe
        elif key == "representation":
            from .representation import describe
        elif key == "iterations":
            from .iterations import describe
        elif key == "uses":
            from .uses import describe
        elif key == "use_paths":
            from .use_paths import describe
        elif key == "arguments":
            from .arguments import describe
        elif key == "promotions":
            from .promotions import describe
        elif key == "api_contracts":
            from .api_contracts import describe
        elif key == "boxing":
            from .boxing import describe
        elif key == "comparison_methods":
            from .comparison_methods import describe
        elif key == "discarded":
            from .discarded import describe
        elif key == "invocations":
            from .invocations import describe
        elif key == "path_counts":
            from .path_counts import describe
        elif key == "serial_fields":
            from .serial_fields import describe
        elif key == "sql_indexes":
            from .sql_indexes import describe
        elif key == "sql_projection":
            from .sql_projection import describe
        elif key == "comparands":
            from .comparands import describe
        elif key == "module_bindings":
            from .module_bindings import describe
        elif key == "binding_paths":
            from .binding_paths import describe
        elif key == "event_order":
            from .event_order import describe
        elif key == "copy_members":
            from .copy_members import describe
        elif key == "text_comparison":
            from .text_comparison import describe
        elif key == "number_formats":
            from .number_formats import describe
        elif key == "array_ownership":
            from .array_ownership import describe
        elif key == "declared_truth":
            from .declared_truth import describe
        elif key == "record_comparison":
            from .record_comparison import describe
        elif key == "argument_origins":
            from .argument_origins import describe
        elif key == "data_models":
            from .data_models import describe
        elif key == "size_measure":
            from .size_measure import describe
        elif key == "call_binding":
            from .call_binding import describe
        elif key == "declaration_binding":
            from .declaration_binding import describe
        elif key == "int_summaries":
            from .int_summaries import describe
        elif key == "predicate_table":
            from .predicate_table import describe
        elif key == "type_partitions":
            from .type_partitions import describe
        elif key == "field_mapping":
            from .field_mapping import describe
        elif key == "sql_predicate":
            from .sql_predicate import describe
        elif key == "interleavings":
            from .interleavings import describe
        elif key == "alias_events":
            from .alias_events import describe
        elif key == "byte_order":
            from .byte_order import describe
        elif key == "finite_influence":
            from .finite_influence import describe
        elif key == "class_state":
            from .class_state import describe
        elif key == "assignment_pairs":
            from .assignment_pairs import describe
        elif key == "input_contexts":
            from .input_contexts import describe
        elif key == "argument_slots":
            from .argument_slots import describe
        elif key == "named_inputs":
            from .named_inputs import describe
        elif key == "local_slots":
            from .local_slots import describe
        elif key == "local_uses":
            from .local_uses import describe
        elif key == "copy_policy":
            from .copy_policy import describe
        elif key == "destructor_dispatch":
            from .destructor_dispatch import describe
        elif key == "serialization_methods":
            from .serialization_methods import describe
        elif key == "doc_bindings":
            from .doc_bindings import describe
        elif key == "projection_names":
            from .projection_names import describe
        elif key == "switch_routes":
            from .switch_routes import describe
        elif key == "native_updates":
            from .native_updates import describe
        elif key == "go_updates":
            from .go_updates import describe
        elif key == "number_bits":
            from .number_bits import describe
        elif key == "completion_order":
            from .completion_order import describe
        elif key == "event_protocol":
            from .event_protocol import describe
        elif key == "guarded_events":
            from .guarded_events import describe
        elif key == "object_relations":
            from .object_relations import describe
            if self._packed_relations is not None:
                cached = self._packed_relations.get(token)
                if cached is not None:
                    return cached
        elif key == "guard_effects":
            from .guard_effects import describe
        elif key == "event_balance":
            from .event_balance import describe
        elif key == "exception_routes":
            from .exception_routes import describe
        elif key == "assertion_paths":
            from .assertion_paths import describe
        elif key == "local_assertions":
            from .local_assertions import describe
        elif key == "finite_assertions":
            from .finite_assertions import describe
        elif key == "arity":
            from .arity import describe
        else:
            raise ValueError("unknown local query")
        if assertion_options is not None:
            result = describe(self._dataflow, file, node, unit, contract=assertion_options)
        else:
            result = describe(self._resolver if key in _RESOLVER_ONLY else self._dataflow,
                              file, node, unit)
        if key == "iterations" and result.get("proof") == "builtin-range":
            result["assumptions"] = ["standard Python builtins"]
        # Do not pin large path histories in the shared 128-entry cache.
        # These limits constrain retention, never the observation itself.
        if key == "guard_effects" and sum(len(r["events"]) for r in result["rows"]) > 96:
            return result
        if key == "object_relations":
            weight = (sum(len(result[k]) for k in ("pairs", "fields", "allocations", "calls"))
                      + len(result["groups"]) * (1 + len(result["variables"])))
            if weight > 96:
                if self._packed_relations is None:
                    self._packed_relations = _PackedRelations()
                self._packed_relations.put(token,result)
                return result
        # Each supported result has its own hard cap on evidence and ranges.
        self._special[token] = result
        if len(self._special) > 128:
            self._special.popitem(last=False)
        return result

    @cached_property
    def _result_owners(self):
        from .result_owners import ResultOwners
        return ResultOwners(self.evaluator)

    def _ensure_resolver(self):
        if self._resolver is None:
            from .typed_calls import TypedCalls
            self._resolver = TypedCalls(self.evaluator, unit_for=self._unit)

    def _ensure_aliases(self):
        if self._aliases is None:
            from .aliases import AliasIndex
            self._ensure_resolver()
            self._aliases = AliasIndex(self.evaluator, self._resolver, self._unit)
        return self._aliases

    def _ensure_callers(self):
        if self._callers is None:
            from .callers import Callers
            self._ensure_resolver()
            self._callers = Callers(self.evaluator, self._resolver, self._unit)
        return self._callers

    def _storage_callers(self, lang, storage):
        from .callers import Callers
        if storage == "fields" and lang in ("c", "cpp", "rust"):
            if self._record_callers is None:
                from .native_records import RecordCalls
                resolver = RecordCalls(self.evaluator, unit_for=self._unit)
                self._record_callers = Callers(self.evaluator, resolver, self._unit)
            return self._record_callers
        if storage == "indexed" and lang == "cpp":
            if self._array_callers is None:
                from .native_cells import ArrayCalls
                resolver = ArrayCalls(self.evaluator, unit_for=self._unit)
                self._array_callers = Callers(self.evaluator, resolver, self._unit)
            return self._array_callers
        return self._ensure_callers()

    def _ensure_scalar_callers(self):
        if self._scalar_callers is None:
            from .callers import Callers
            from .scalar_declarations import ScalarResolver
            resolver = ScalarResolver(self.evaluator, unit_for=self._unit)
            self._scalar_callers = Callers(self.evaluator, resolver, self._unit)
        return self._scalar_callers

    def _ensure_flow(self):
        if self._dataflow is None:
            from .dataflow import DataFlow
            self._ensure_resolver()
            self._dataflow = DataFlow(self.evaluator, self._resolver, self._unit, calls=self._call_values)
            self._call_values = self._dataflow.calls
        return self._dataflow

    def _extended(self, key: str, file: str, node: Node, unit: _Unit) -> dict:
        if key in ("input_transfer", "transfer_graph"):
            return _incomplete((key,), "expected an explicit entry parameter")[key]
        if key == "query_outline":
            from .query_outline import describe
            return describe(None, file, node, unit)
        if key == "sequence_state":
            from .sequence_state import describe
            return describe(None, file, node, unit)
        if key == "loop_work":
            from .loop_work import describe
            return describe(None, file, node, unit)
        if key == "ir":
            return unit.ir.describe(node)
        if key == "reaching":
            return unit.reaching.describe(node)
        if key == "slice":
            return unit.data_slice.describe(node)
        if key == "obligations":
            return unit.read_obligations.describe(node)
        if key == "relations":
            return unit.relations.describe(node)
        if key == "initialization":
            return unit.initialization.describe(node)
        if key == "binding":
            if unit.lang != "python":
                return {"complete": False, "reasons": ["requires Python lexical scope"], "status": "unknown"}
            if self._python is None:
                self._python = OrderedDict()
            if file not in self._python:
                from .py_bindings import PythonBindings
                self._python[file] = PythonBindings(file, self.evaluator.root_of(file))
                if len(self._python) > 16:
                    self._python.popitem(last=False)
            self._python.move_to_end(file)
            return self._python[file].describe(node)
        if key == "identities":
            return unit.identities.describe(node)
        if key == "dominance":
            from .control_plus import describe
            return describe(unit, node)
        if key == "scoped_symbols":
            from .scoped_symbols import describe
            return describe(unit, node)
        if key == "allocation_contexts":
            if unit.lang != "java":
                return dict(complete=False, reasons=["requires Java allocation contexts"])
            if self._allocation_contexts is None:
                from .allocation_contexts import AllocationContexts
                self._allocation_contexts = AllocationContexts(self.evaluator, self._unit)
            return self._allocation_contexts.describe(file, node, unit)
        if key == "receiver_constraints":
            if unit.lang != "java":
                return dict(complete=False, reasons=["requires Java receiver flow"])
            if self._receiver_flow is None:
                from .receiver_sets import JoinedCalls, JoinedFlow
                resolver = JoinedCalls(self.evaluator, unit_for=self._unit)
                self._receiver_flow = JoinedFlow(self.evaluator, resolver, self._unit)
            return self._receiver_flow.describe("inferred", file, node, unit)
        if key == "correlated_constraints":
            if unit.lang != "java":
                return dict(complete=False, reasons=["requires Java receiver flow"])
            if self._correlated_flow is None:
                from .correlated import CorrelatedCalls, CorrelatedFlow
                resolver = CorrelatedCalls(self.evaluator, unit_for=self._unit)
                self._correlated_flow = CorrelatedFlow(self.evaluator, resolver, self._unit)
            return self._correlated_flow.describe("inferred", file, node, unit)
        if key == "stable_constraints":
            if unit.lang != "java":
                return dict(complete=False, status="unsupported", reasons=["requires Java integral storage"])
            if self._stable_flow is None:
                from .receiver_calls import ReceiverCalls
                from .stable_constraints import StableFlow
                resolver = ReceiverCalls(self.evaluator, unit_for=self._unit)
                self._stable_flow = StableFlow(self.evaluator, resolver, self._unit)
            return self._stable_flow.describe("inferred", file, node, unit)
        if key == "inferred_constraints":
            if unit.lang != "java":
                return dict(complete=False, reasons=["requires Java integral storage"])
            if self._inferred_flow is None:
                from .receiver_calls import ReceiverCalls, ReceiverFlow
                resolver = ReceiverCalls(self.evaluator, unit_for=self._unit)
                self._inferred_flow = ReceiverFlow(self.evaluator, resolver, self._unit)
            return self._inferred_flow.describe("inferred", file, node, unit)
        if key in _INTEGER_FACTS:
            if unit.lang != "java":
                return dict(complete=False, reasons=["requires Java integral storage"])
            if self._integer_flow is None:
                from .integer_calls import IntegerCalls
                from .integer_storage import IntegerFlow
                resolver = IntegerCalls(self.evaluator, unit_for=self._unit)
                self._integer_flow = IntegerFlow(self.evaluator, resolver, self._unit)
            return self._integer_flow.describe(_INTEGER_FACTS[key], file, node, unit)
        if key in _PARTITION_FACTS:
            if unit.lang != "java":
                return dict(complete=False, reasons=["requires Java integral storage"])
            if self._partition_flow is None:
                from .partition import PartitionCalls, PartitionFlow
                resolver = PartitionCalls(self.evaluator, unit_for=self._unit)
                self._partition_flow = PartitionFlow(self.evaluator, resolver, self._unit)
            return self._partition_flow.describe(_PARTITION_FACTS[key], file, node, unit)
        self._ensure_resolver()
        if key == "types":
            return self._resolver.types.describe(file, node)
        if key in _RESOLVER_ONLY:
            return self._local_query(key, file, node, unit)
        if key in {"callers", "contexts", "argument_sources"}:
            self._ensure_callers()
            if key == "callers":
                return self._callers.describe(file, node, unit)
            if key == "argument_sources":
                if self._argument_sources is None:
                    from .argument_sources import ArgumentSources
                    self._argument_sources = ArgumentSources(self._callers, literal_endpoints=self._literal_endpoints)
                return self._argument_sources._snapshot(file, node, unit)
        if key == "dependencies":
            if self._dependencies is None:
                from .dependencies import Dependencies
                self._dependencies = Dependencies(self.evaluator, self._resolver)
            return self._dependencies.describe(file, node)
        if key in {"state", "constraints", "reachability", "contexts"} or key in _LOCAL_QUERIES:
            self._ensure_flow()
            if key == "contexts":
                if self._contexts is None:
                    from .contexts import Contexts
                    self._contexts = Contexts(self._dataflow, self._callers)
                return self._contexts.describe(file, node, unit)
            if key in _LOCAL_QUERIES:
                return self._local_query(key, file, node, unit)
            return self._dataflow.describe(key, file, node, unit)
        if key == "interproc":
            if self._call_values is None:
                from .call_values import CallValues
                self._call_values = CallValues(self.evaluator, self._resolver, unit_for=self._unit)
            return self._call_values.describe(file, node)
        if key == "parameters":
            if self._roles is None:
                from .parameter_roles import ParameterRoles
                self._roles = ParameterRoles(self.evaluator, self._resolver, unit_for=self._unit)
            return self._roles.describe(file, node)
        return self._ensure_aliases().describe(file, node)

    def _describe(self, file: str, node: Node, names: tuple[str, ...]) -> dict:
        lang = self.evaluator.language_of(file)
        try:
            anchor = enclosing(node)
            unit = self._unit(anchor, lang)
            result = {}
            for key in names:
                if key == "syntax":
                    part = syntax(node, anchor, lang)
                elif key == "symbols":
                    part = unit.bindings.describe(node)
                elif key == "control":
                    part = unit.cfg.describe(node)
                elif key == "flow":
                    part = unit.flow(result if node == anchor else None)
                elif key == "calls":
                    group = analysis_group(lang)
                    if group not in self._calls:
                        self._calls[group] = CallIndex(self.evaluator, group)
                    part = unit.calls(self._calls[group])
                elif key in EXTENDED:
                    try:
                        part = self._extended(key, file, node, unit)
                    except (ValueError, RecursionError) as exc:
                        reason = legacy_failure(exc)
                        part = {"complete": False, "reasons": [reason]}
                elif node.type in FUNCTIONS:
                    part = self._returns(file, node)
                else:
                    c_bool = partial(self.evaluator._c_bool_context, file) if lang == "c" else None
                    part = unit.value(node, c_bool)
                result[key] = part
            return result
        except (ValueError, RecursionError) as exc:
            return _incomplete(names, legacy_failure(exc))

    def facts_for(self, file: str, nodes: list[Node | None], names: tuple[str, ...], *,
                  probe: bool = False) -> list[dict]:
        """Internal batch. All nodes must belong to the given source file."""
        answers = {}
        for node in nodes:
            if node not in answers:
                answers[node] = (self._describe(file, node, names) if node else
                                 _incomplete(names, self.evaluator.source_error(file) or "no exact node"))
        if "value" in names:
            # Explicit state requests can also answer an otherwise incomplete
            # expression value. Keep the cheap standalone pass independent of CFGs.
            if "state" in names or "integer_state" in names or "partition_state" in names:
                source = ("state" if "state" in names else
                          "integer_state" if "integer_state" in names else "partition_state")
                for node, data in answers.items():
                    state = data[source]
                    if (node is not None and node.type not in FUNCTIONS and not data["value"]["complete"]
                            and state["complete"] and "value" in state):
                        data["value"] = dict(complete=True, reasons=[], kind=state["kind"],
                                             value=state["value"], basis=source,
                                             evidence=state["evidence"])
            # Only pay for the string adapter on expressions the scalar pass
            # could not resolve. Retain cross-file and finite string evidence.
            pending = [node for node, data in answers.items()
                       if node and node.type not in FUNCTIONS and not data["value"]["complete"]]
            if pending:
                queries = [(*n.byte_range, None) for n in pending]
                if probe and len(queries) > 1:
                    try:
                        with probe_strings():
                            strings = self.evaluator.at_many(file, queries)
                    except RetryIndividually:
                        # Keep the scalar work and preserve the original order
                        # for adapters that need a per-query declaration budget.
                        strings = [self.evaluator.at_many(file, [q])[0] for q in queries]
                else:
                    strings = self.evaluator.at_many(file, queries)
                for n, answer in zip(pending, strings, strict=True):
                    if answer.reason is not None:
                        continue
                    proof = answer.to_dict(explain=True)["explanation"]
                    reasons = ["string evidence truncated"] if proof["truncated"] else []
                    if not proof["steps"]:
                        reasons.append("string evidence unavailable")
                    answers[n]["value"] = dict(complete=not reasons, reasons=reasons,
                                               kind="string" if len(answer.values) == 1 else "finite",
                                               value=answer.values[0] if len(answer.values) == 1 else list(answer.values),
                                               explanation=proof)
        return [answers[n] for n in nodes]

    def annotate(self, records, *, captures=None, facts="state", window: int | None = None):
        """Stream original ast-grep records with an additional analysis field.

        Accept an iterable of mappings or a text stream. Use the whole match,
        one capture, or a rule-to-capture mapping. This view already owns all
        source text. A record cannot add files. Original metadata is shared
        read-only. Analysis results are detached from this snapshot.

        An optional window of 1 to 2048 records uses a fresh query cache
        for each window. Trees, declarations and individual limits are shared
        or unchanged. The source map must include all required support files.
        """
        from .records import _annotations
        return _annotations(self, records, captures, select_facts(facts), window)

    def at_many(self, file: str, ranges: Iterable[tuple[int, int]], *,
                facts: str | Iterable[str] = DEFAULT_FACTS) -> list[dict]:
        names = select_facts(facts)
        if "sql_projection" in names and file in self.evaluator._sql_fragments:
            return self._sql_projections(file, ranges, names)
        nodes = []
        for start, end in ranges:
            if len(nodes) >= 2048:
                raise ValueError("inspection query limit exceeded")
            nodes.append(self.evaluator.exact_node(file, start, end))
        return self._render(file, nodes, names)

    def _sql_projections(self, file, ranges, names):
        """Only this opt-in fact may use a separate, bounded parser view."""
        from .sql_fragments import project
        if self._projections is None:
            self._projections = OrderedDict()
        if file not in self._projections or (self._projections[file] is None and is_strict()):
            self._projections[file] = project(self.evaluator._sql_fragments[file])
            if len(self._projections) > 4:
                self._projections.popitem(last=False)
        self._projections.move_to_end(file)
        view = self._projections[file]
        spans = []
        for start, end in ranges:
            if len(spans) >= 2048:
                raise ValueError("inspection query limit exceeded")
            spans.append((start, end))
        rows = self._render(file, [None] * len(spans), names)
        if view is not None:
            answers = {}
            for row, (start, end) in zip(rows, spans, strict=True):
                if type(start) is not int or type(end) is not int:
                    continue
                if (start, end) not in answers:
                    answers[start, end] = view.describe(file, start, end)
                if answer := answers[start, end]:
                    site, conclusion = answer
                    row.update(_detach(site))
                    row["facts"]["sql_projection"] = _detach(conclusion)
        return rows

    def screen_operators(self, file: str, ranges: Iterable[tuple[int, int]], *, fact: str) -> list[dict]:
        """Keep input order and mark proven non-members of a binary operator family.

        Invalid spans, unsupported node shapes and ambiguous syntax never justify
        skipping analysis. Selection is purely syntactic, independent of values.
        """
        if fact not in _OPERATORS:
            raise ValueError("operator selection requires shifts, shift_operands or quotients")
        eligible, indexes, rows = [], [], []
        for start, end in ranges:
            if len(rows) >= 2048:
                raise ValueError("inspection query limit exceeded")
            node = self.evaluator.exact_node(file, start, end)
            info = {"fact": fact, "status": "unknown"}
            if (node and (node.type in {"binary_expression", "binary_operator"}
                          or fact == "shift_operands" and node.type == "assignment_statement"
                          and self.evaluator.language_of(file) == "go") and not node.has_error
                    and node.byte_range == (start, end) and node.child_count <= 32):
                left, op, right = (node.child_by_field_name(k) for k in ("left", "operator", "right"))
                if (op and left and right and not op.is_named and not op.is_missing
                        and left.end_byte <= op.start_byte < op.end_byte <= right.start_byte
                        and op.end_byte - op.start_byte <= 8 and op.text == op.type.encode()):
                    info.update(operator=op.type, status=("applicable" if op.type in _OPERATORS[fact]
                                                          else "other-operator"))
            if info["status"] == "other-operator":
                rows.append(dict(file=file, language=self.evaluator.language_of(file), **position(node),
                                 facts={}, applicability=info))
            else:
                indexes.append(len(rows))
                eligible.append(node)
                rows.append(dict(applicability=info))
        if eligible:
            for i, result in zip(indexes, self._render(file, eligible, (fact,)), strict=True):
                rows[i].update(result)
        return rows

    def _render(self, file, nodes, names, *, probe=False):
        output = []
        lang = self.evaluator.language_of(file)
        for n, data in zip(nodes, self.facts_for(file, nodes, names, probe=probe), strict=True):
            location = position(n) if n else {}
            scope = list(self._scopes.describe(n, lang).names) if n else []
            # One explicit sequence query already owns its rendered lists and
            # positions. Duplicate nodes in a batch still require separate copies.
            if names != ("sequence_state",) or len(nodes) != 1:
                data = _detach_facts(data)
            output.append(dict(file=file, language=lang, scope=scope, facts=data, **location))
        return output

    def at(self, file: str, start: int, end: int, *, facts=DEFAULT_FACTS) -> dict:
        return self.at_many(file, [(start, end)], facts=facts)[0]

    def decide(self, request: Request) -> Decision:
        """Inspect a single Request, separating expected issues from faults."""
        return decide_many(self, (request,))[0]

    def decide_many(self, requests: Iterable[Request]) -> list[Decision]:
        """Return ordered Decisions for up to 2048 single-fact Requests."""
        return decide_many(self, requests)

    def assess(self, file: str, start: int, end: int, *, fact: str, contract: dict) -> dict:
        """Evaluate one explicit contract over exact byte ranges in this snapshot."""
        from .contracts import assess
        return assess(self, file, start, end, fact, contract)

    def measure_text(self, file: str, start: int, end: int, *, required_unit: str) -> dict:
        """Compare the native length at these exact bytes with a specified unit."""
        from .units_of_text import measure
        return measure(self, file, start, end, required_unit)

    def at_position(self, file: str, line: int, column: int, *, facts=DEFAULT_FACTS, unit=False) -> dict:
        names = select_facts(facts)
        if self.evaluator.source_error(file):
            return self._render(file, [None], names)[0]
        node = self.evaluator.node_at(file, line, column)
        if unit:
            node = enclosing(node)
        elif node.type in {"string_content", "string_fragment", "string_start", "string_end",
                            "escape_sequence", "interpreted_string_literal_content",
                            "raw_string_literal_content"} and node.parent:
            node = node.parent
        return self._render(file, [node], names)[0]
