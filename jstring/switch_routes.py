"""Direct structural paths between adjacent switch headers, with graph witnesses."""
from __future__ import annotations

from typing import NamedTuple

from tree_sitter import Node

from .control import _LOOPS, _Stop
from .control_plus import _CASE, _ECMA, _SWITCH, _case, _literal_label
from .ir import contains
from .model import children
from .predicates import parts
from .structure import CALLS, enclosing, position


_NATIVE = {"c", "cpp"}
_LANGUAGE = {
    "java": ("switch_expression", {"method_declaration"}),
    "go": ("expression_switch_statement", {"function_declaration", "method_declaration"}),
    **dict.fromkeys(_NATIVE, ("switch_statement", {"function_definition"})),
    **dict.fromkeys(_ECMA, ("switch_statement", {
        "function_declaration", "function_expression", "method_definition", "arrow_function",
    })),
}
_ARMS = {
    "java": {"switch_block_statement_group", "switch_rule"},
    "go": {"expression_case", "default_case"},
    **dict.fromkeys(_NATIVE, {"case_statement"}),
    **dict.fromkeys(_ECMA, {"switch_case", "switch_default"}),
}
_UNSUPPORTED = CALLS | {
    "try_statement", "try_with_resources_statement", "try_block", "synchronized_statement",
    "labeled_statement", "goto_statement", "defer_statement", "go_statement", "with_statement",
    "function_declaration", "function_expression", "arrow_function", "lambda_expression", "func_literal",
    "class_declaration", "class_body", "await_expression", "yield_expression", "yield_statement",
    "pattern", "guard", "throw_expression", "type_switch_statement", "select_statement",
}
_LIMIT = "switch route budget exceeded"
_TARGET = "expected one complete ordinary switch statement in a function"


class _Unknown(Exception):
    pass


def _require(condition, reason="unsupported switch structure"):
    if not condition:
        raise _Unknown(reason)


class _Clause(NamedTuple):
    node: Node
    start: Node
    values: tuple[Node, ...]
    default: bool
    empty: bool
    arrow: bool

    def header(self):
        result = position(self.start)
        if self.values:
            result["byteOffset"]["end"] = self.values[-1].end_byte
        return dict(**result, kind="default" if self.default else "case",
                    values=[position(v) for v in self.values])


def _clause(arm, lang):
    _require(arm.type in _ARMS[lang], "expected direct switch clauses")
    tokens = parts(arm)
    _require(len(tokens) >= 2)
    if lang == "java":
        _require(tokens[0].type == "switch_label" and tokens[1].type in {":", "->"})
        header = parts(tokens[0])
        _require(header and header[0].type in {"case", "default"})
        first, delim = header[0], 1
        values = tuple(children(tokens[0]))
        default = first.type == "default"
        # Java 21 permits 'case null, default'. Some grammars expose
        # the latter token as an identifier. Its default is independent
        # of the older CFG's dispatch representation.
        if not default and any(item.text == b"default" for item in header[1:]):
            _require(len(header) == 4 and header[1].type == "null_literal"
                     and header[2].type == "," and header[3].text == b"default")
            default = True
    else:
        first = tokens[0]
        _require(first.type in {"case", "default"})
        default = first.type == "default"
        value = arm.child_by_field_name("value")
        delim = 1 if default else 2
        _require(len(tokens) > delim and tokens[delim].type == ":"
                 and (not value if default else tokens[1] == value))
        values = () if default else tuple(children(value)) if lang == "go" else (value,)
    _require(default or values, "missing case value")
    # An explicit semicolon can be anonymous in a Java syntax tree.
    return _Clause(arm, first, values, default, len(tokens) == delim + 1, tokens[delim].type == "->")


def _statement_position(node):
    parent = node.parent
    return parent is not None and (parent.type in {"block", "switch_block_statement_group", "labeled_statement"}
                                   or parent.type in {"if_statement", "while_statement", "do_statement",
                                                      "for_statement", "enhanced_for_statement"}
                                   and any(parent.child_by_field_name(k) == node
                                           for k in ("body", "consequence", "alternative")))


def _selection(flow, file, node, unit):
    _require(isinstance(node, Node) and type(file) is str and 0 < len(file) <= 512, _TARGET)
    ev, lang = flow.ev, getattr(unit, "lang", None)
    root = ev.root_of(file)
    owner = getattr(unit, "node", None)
    _require(root and not root.has_error and lang in _LANGUAGE and ev.language_of(file) == lang
             and node.type == _LANGUAGE[lang][0] and owner and owner.type in _LANGUAGE[lang][1], _TARGET)
    _require(len(ev._data[file]) <= 16_384 and owner.descendant_count <= 4096, _LIMIT)
    _require(ev.exact_node(file, *node.byte_range) == node and enclosing(node) == owner,
             "selection outside the supplied function")
    return direct_clauses(node, lang, root, ev._data[file])


def direct_clauses(node, lang, root, data):
    _require(lang in _LANGUAGE and node.type == _LANGUAGE[lang][0], _TARGET)
    if lang == "java":
        _require(_statement_position(node), "expected a switch statement in statement position")
    if lang == "go":
        excluded = (node.child_by_field_name("value"), node.child_by_field_name("initializer"))
        arms = [item for item in children(node) if item not in excluded]
    else:
        body = node.child_by_field_name("body")
        _require(body and body.type in {"switch_body", "switch_block", "compound_statement"},
                 "expected a direct switch body")
        arms = children(body)
    _require(len(arms) <= 128, _LIMIT)
    if lang in _NATIVE:
        # An indirect C or C++ label can belong to this very switch,
        # whereas a nested switch always introduces its own label owner.
        _require(root.descendant_count <= 8192, _LIMIT)
        _require(b"\\\n" not in data and b"\\\r" not in data
                 and b"??/" not in data, "unsupported source translation")
        pending = [root]
        while pending:
            part = pending.pop()
            _require(not part.type.startswith("preproc_"), "unresolved preprocessing context")
            pending.extend(children(part))
        pending = list(arms)
        while pending:
            part = pending.pop()
            if part.type in _SWITCH:
                continue
            _require(part.type != "case_statement" or part.parent == body, "indirect label")
            pending.extend(children(part))
    clauses = [_clause(arm, lang) for arm in arms]
    _require(sum(c.default for c in clauses) <= 1, "duplicate default")
    return clauses


def _call_statement(call):
    """A single invocation statement with no independently evaluated control."""
    stmt = call.parent
    if (call.type not in {"call_expression", "method_invocation"} or stmt is None
            or stmt.type != "expression_statement" or children(stmt) != [call]):
        return None
    tokens = parts(call)
    if (len(tokens) != 2 or tokens[0].type != "identifier"
            or tokens[1].type not in {"arguments", "argument_list"}):
        return None
    args = children(tokens[1])
    if len(args) > 8 or any(arg.type not in {
        "identifier", "number", "number_literal", "decimal_integer_literal", "int_literal", "true", "false",
    } for arg in args):
        return None
    return stmt


def _jump_owner(jump, kind):
    owner = jump
    for _ in range(64):
        owner = owner.parent
        if owner is None:
            break
        if owner.type in _LOOPS or (kind == "break" and owner.type in _SWITCH):
            return owner
    raise _Unknown("unresolved local jump owner")


def _call_blocks(node, statements, report, syntax, edges):
    # Compare the paths with and without the normal successors of calls.
    # Copies, handlers and expression-level continuations are not covered.
    outgoing = {}
    for edge in report["edges"]:
        outgoing[edge["from"]] = edge["kind"]
    stops = set()
    for i, part in enumerate(syntax):
        kind = report["blocks"][i]["kind"]
        if part in statements:
            _require(kind == "statement" and len(edges[i]) == 1
                     and outgoing[i] in {"next", "back", "fallthrough"}, "ambiguous call continuation")
            stops.add(i)
        elif kind in {"break", "continue"} and contains(node, part):
            _require(len(edges[i]) == 1 and outgoing[i] == kind and not children(part), "nonlocal jump")
            target = syntax[edges[i][0]]
            _require(contains(_jump_owner(part, kind), target) == (kind == "continue"),
                     "inconsistent local jump target")
    _require(len(stops) == len(statements) == len({syntax[i] for i in stops}), "missing or copied call")
    return stops


def _anchors(unit, node, clauses):
    _require(len(clauses) <= 64 and all(len(c.values) <= 32 for c in clauses), _LIMIT)
    _require(len({c.arrow for c in clauses}) <= 1, "mixed switch forms")
    if unit.lang in _NATIVE and clauses:
        _require(not clauses[-1].empty, "trailing native label requires a dialect")
    if unit.lang not in _ECMA:
        # A spelling check can exclude simple duplicates without claiming
        # to establish constant-expression validity or converted values.
        values = [v.text for clause in clauses for v in clause.values]
        _require(len(values) == len(set(values)), "repeated case spelling")
    statements = set()
    pending = [node]
    while pending:
        part = pending.pop()
        if part.type in _UNSUPPORTED:
            stmt = _call_statement(part)
            _require(stmt is not None, "unsupported switch operation or control")
            statements.add(stmt)
            _require(len(statements) <= 64, _LIMIT)
        if unit.lang == "cpp":
            if part.type == "if_statement":
                _require(not any(t.type in {"constexpr", "consteval"} for t in parts(part)),
                         "compile-time branch")
            if part.type == "declaration":
                hint = part.child_by_field_name("type")
                _require(hint and hint.type == "primitive_type", "unsupported object lifetime")
        pending.extend(children(part))
    graph = unit.deep_cfg
    report = graph.describe(node)
    _require(report["complete"] and len(report["selectedBlocks"]) == 1,
             "incomplete or copied switch graph")
    start, = report["selectedBlocks"]
    blocks, syntax = report["blocks"], graph.block_nodes()
    _require(blocks[start]["kind"] == "switch", "missing switch entry")
    # For literal dispatch the first block of each arm is its own label.
    # Ordered JS/Go tests can bypass that label, so require direct anchors.
    entries = {}
    edges = [[] for _ in blocks]
    for edge in report["edges"]:
        src, dst = edge["from"], edge["to"]
        edges[src].append(dst)
        if src == start and edge["kind"] in {"case", "default"}:
            _require(syntax[dst] not in entries, "ambiguous dispatch anchor")
            entries[syntax[dst]] = dst
    ordered = []
    for clause in clauses:
        label, default, _ = _case(clause.node)
        if not default and unit.lang in _ECMA | {"go"}:
            _require(_literal_label(label, unit.lang), "ordered case evaluation")
        _require(default == clause.default and label in entries, "unmodeled switch dispatch")
        entry = entries[label]
        _require(blocks[entry]["kind"] == ("default" if default else "case"), "inconsistent dispatch anchor")
        ordered.append(entry)
    _require(len(entries) == len(ordered), "unmatched dispatch anchors")
    stops = _call_blocks(node, statements, report, syntax, edges) if statements else frozenset()
    return ordered, edges, syntax, stops


def _path(arm, start, target, edges, syntax, stops=()):
    # Search only from this label. A branch's false edge or a nested
    # break can lead directly to the next header, even without a graph
    # edge named 'fallthrough'. Leaving the arm ends this path.
    parents, queue = {start: None}, [start]
    for current in queue:
        if current in stops:
            continue
        for nxt in edges[current]:
            if nxt == target:
                path = [target]
                while current is not None:
                    path.append(current)
                    current = parents[current]
                return path[::-1]
            if nxt not in parents and contains(arm, syntax[nxt]):
                parents[nxt] = current
                queue.append(nxt)
    return []


def _routes(unit, node, clauses):
    entries, edges, syntax, stops = _anchors(unit, node, clauses)
    rows, conditional = [], False
    for i, clause in enumerate(clauses):
        path, falls = [], False
        if i + 1 < len(entries):
            if clause.empty:
                falls = None
            elif not clause.arrow:
                path = _path(clause.node, entries[i], entries[i + 1], edges, syntax)
                # The normal CFG is an upper bound. A path avoiding all
                # calls survives even if none of them returns. Failure of
                # the upper search also settles the lower search.
                if stops and not stops.isdisjoint(path):
                    direct = _path(clause.node, entries[i], entries[i + 1], edges, syntax, stops)
                    if direct:
                        path = direct
                    else:
                        conditional = True
                if path and unit.lang == "go":
                    _require(syntax[path[-2]].type == "fallthrough_statement", "implicit Go transfer")
                falls = bool(path)
        rows.append(dict(labels=[clause.header()], empty=clause.empty, fallsThrough=falls,
                         form="arrow" if clause.arrow else "colon", entry=entries[i], blockPath=path))
    return rows, conditional


def describe(flow, file, node, unit):
    """Select one entire ordinary switch statement. Default presence has a separate proof."""
    site = position(node) if isinstance(node, Node) else dict(line=None, byteOffset=None)
    result = dict(kind="switch-routes", **site, complete=False, defaultComplete=False, hasDefault=None,
                  groups=[], reasons=[], assumptions=[])
    try:
        clauses = _selection(flow, file, node, unit)
        result.update(defaultComplete=True, hasDefault=any(c.default for c in clauses))
        groups, conditional = _routes(unit, node, clauses)
        assumptions = ["well-formed ordinary switch with normal scalar evaluations",
                       "direct structural paths only, independent branch outcomes"]
        if conditional:
            result["reasons"] = ["route depends on normal call completion"]
            result["underNormalCalls"] = dict(complete=True, groups=groups,
                                               assumptions=[*assumptions, "standalone statement calls return normally"])
        else:
            result.update(complete=True, groups=groups, assumptions=assumptions)
    except (_Unknown, _Stop, ValueError) as exc:
        result["reasons"] = [str(exc)]
    return result
