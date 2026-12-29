"""Conservative reuse of local function facts between two review snapshots."""
from __future__ import annotations

from collections import defaultdict
from functools import partial

from .languages import analysis_group
from .structure import CALLS, CallIndex, function_name, position

_LOCAL = {"syntax", "symbols", "control", "flow", "dominance", "ir", "reaching"}
_STATE = {"state", "constraints"}
_EXTENDED = {"parameters", "interproc", "aliases", "types"} | _STATE
# Closed scalar syntax only. Unknown constructs, accesses, calls (even failed
# lookups) and aggregate allocations require re-evaluation.
_SCALAR = {
    "parameters", "formal_parameters", "formal_parameter", "required_parameter", "parameter",
    "function_declarator", "parameter_list", "parameter_declaration", "modifiers",
    "primitive_type", "integral_type", "floating_point_type", "boolean_type", "predefined_type",
    "type_annotation", "mutable_specifier", "block", "statement_block", "compound_statement",
    "return_statement", "return_expression", "expression_statement", "local_variable_declaration",
    "variable_declaration", "lexical_declaration", "variable_declarator", "declaration",
    "init_declarator", "let_declaration", "assignment", "assignment_expression", "augmented_assignment",
    "if_statement", "if_expression", "elif_clause", "else_clause", "condition_clause",
    "parenthesized_expression", "binary_expression", "binary_operator", "comparison_operator",
    "boolean_operator", "not_operator", "unary_expression", "unary_operator", "conditional_expression",
    "ternary_expression", "true", "false", "boolean_literal", "none", "null", "null_literal",
    "string", "string_literal", "string_start", "string_end", "string_content", "string_fragment",
    "escape_sequence",
}


def _matches(old, new, before, after, lang):
    """Match declaration order and all bytes outside changed function bodies.

    A file with a changed module, an added declaration, a renamed function,
    overloads, nested functions or a header edit cannot certify its environment.
    """
    if len(old) != len(new):
        return None
    matches, names = [], set()
    left = right = 0
    for a, b in zip(old, new, strict=True):
        x, y = a.node, b.node
        if a.rule != "function" or b.rule != "function" or x.type != y.type:
            return None
        name = function_name(x, lang)
        if not name or name in names or x.start_byte < left or y.start_byte < right:
            return None
        names.add(name)
        if before[left:x.start_byte] != after[right:y.start_byte]:
            return None
        left, right = x.end_byte, y.end_byte
        if before[x.start_byte:left] == after[y.start_byte:right]:
            # Keep the parsing context (e.g. a bound arrow's declarator).
            if (x.parent.type == y.parent.type and x.descendant_count == y.descendant_count
                    and x.start_point.column == y.start_point.column):
                matches.append((a, b))
        else:
            p, q = x.child_by_field_name("body"), y.child_by_field_name("body")
            if (not p or not q or
                    before[x.start_byte:p.start_byte].rstrip() != after[y.start_byte:q.start_byte].rstrip()):
                return None
    if before[left:] != after[right:]:
        return None
    return matches


def _changed_c_keyword(base, head, file, part):
    # A directive in another function can affect this unchanged body.
    token = part.type
    if token not in {"true", "false"}:
        if (token not in {"primitive_type", "type_identifier"} or part.end_byte - part.start_byte > 5
                or part.text not in {b"bool", b"_Bool"}):
            return False
        token = part.text.decode()
    return base._c_bool_context(file, token) != head._c_bool_context(file, token)


def _dependencies(node, changed=None):
    """Return zero or one call site. None means the unit needs a fresh query.

    A failed lookup is also a dependency. Empty reported evidence alone cannot
    rule one out. All resolvable direct calls have explicit argument lists.
    """
    if (node.descendant_count > 8192 or node.end_byte - node.start_byte > 512 * 1024
            or not node.child_by_field_name("body")):
        return None
    params = node.child_by_field_name("parameters")
    if params and params.type in {"parameters", "formal_parameters", "parameter_list"} and (
            node.text.count(b"(") == 1 and params.text.startswith(b"(")):
        return ()
    calls = []
    stack = [node]
    while stack:
        part = stack.pop()
        if changed and changed(part):
            return None
        if part.type in CALLS:
            if calls:
                return None
            calls.append(part)
        stack.extend(part.named_children)
    return calls


def _recheck(head, pairs, pending):
    """Re-resolve a single direct edge to a stationary, unchanged leaf.

    Never transplant a failed lookup or a transitive proof. Verify both ends
    before retaining an external position from the baseline.
    """
    leaves = {b.node for a, b in pairs if b.facts is not None and a.span == b.span
              and a.line == b.node.start_point.row + 1}
    if not leaves:
        return
    from .typed_calls import TypedCalls
    # Keep failed speculative lookups out of the fresh query's budgets.
    resolver = TypedCalls(head)
    for a, b, call in pending:
        if (a.span != b.span or a.line != b.node.start_point.row + 1 or
                any(not data["complete"] or len(data.get("calls", ())) != 1 for data in a.facts.values())):
            continue
        try:
            target = resolver.resolve(b.file, call)
        except (ValueError, RecursionError):
            continue
        if target.unit not in leaves:
            continue
        evidence = dict(position(target.unit), file=target.file)
        event = dict(evidence, site=dict(position(call), file=b.file))
        if all(data["calls"] == [event if key == "interproc" else evidence]
               for key, data in a.facts.items()):
            b.facts = a.facts


def _relocate(data, offset, lines):
    if type(data) is list:
        return [_relocate(item, offset, lines) for item in data]
    if type(data) is not dict:
        return data
    result = {k: _relocate(v, offset, lines) for k, v in data.items()}
    if "byteOffset" in data:
        result["line"] += lines
        pos = result["byteOffset"]
        pos["start"] += offset
        pos["end"] += offset
    return result


def reuse(base, head, before, after, old, new, dirty, facts, inspector):
    """Prefill eligible head units. Always leave global call navigation fresh."""
    if not set(facts) <= _LOCAL | _EXTENDED | {"calls"} or facts == ("calls",):
        return
    if len(old) + len(new) > 2048:
        return
    previous, current = defaultdict(list), defaultdict(list)
    for site in old:
        previous[site.file].append(site)
    for site in new:
        current[site.file].append(site)
    candidates, blocked = defaultdict(list), set()
    for file in sorted(before.keys() | after.keys()):
        left, right = base.language_of(file), head.language_of(file)
        if left != right or base.source_error(file) or head.source_error(file):
            blocked.update(analysis_group(lang) for lang in (left, right) if lang)
            continue
        group = analysis_group(left)
        if group not in dirty or group in blocked:
            continue
        if before[file] == after[file]:
            candidates[group].extend((a, b) for a, b in zip(previous[file], current[file], strict=False)
                                     if a.rule == b.rule == "function" and a.node == b.node)
            continue
        pairs = _matches(previous[file], current[file], before[file], after[file], left)
        if pairs is None:
            blocked.add(group)
        else:
            candidates[group].extend(pairs)

    extended = _EXTENDED.intersection(facts)
    state = _STATE.intersection(facts)
    direct = set(facts) <= {"interproc", "parameters", "aliases"}
    for group, pairs in candidates.items():
        if group in blocked or not pairs:
            continue
        calls = None
        if "calls" in facts:
            calls = inspector._calls[group] = CallIndex(head, group)
        pending = []
        for a, b in pairs:
            if not a.digest:
                continue
            changed = (partial(_changed_c_keyword, base, head, a.file)
                       if a.language == "c" and a.node != b.node and extended else None)
            if state:
                if not _local_state(a, b.node, state, inspector, changed):
                    continue
            elif extended:
                dependencies = _dependencies(b.node, changed)
                if dependencies is None:
                    continue
                if dependencies:
                    if direct:
                        pending.append((a, b, dependencies[0]))
                    continue
            if "types" in facts and not _local_types(a):
                continue
            if calls and "basis" not in a.facts["calls"]:
                continue  # An earlier error aborted this whole fact batch.
            offset = b.span[0] - a.span[0]
            lines = b.node.start_point.row + 1 - a.line
            b.facts = {
                key: (calls.describe(b.node, a.language) if key == "calls" else
                      _relocate(data, offset, lines) if offset or lines else data)
                for key, data in a.facts.items()
            }
        if pending:
            _recheck(head, pairs, pending)


def _local_state(site, node, keys, inspector, changed):
    """Only reuse a closed scalar unit with exclusively local evidence."""
    # Go's true, false, nil and len can depend on file or package declarations.
    # Keep those queries on the ordinary solver path.
    if (site.language == "go" or node.descendant_count > 2048 or node.end_byte - node.start_byte > 512 * 1024 or
            node.parent.type not in {"module", "program", "class_body", "source_file", "translation_unit"}):
        return False
    for key in keys:
        proof = site.facts[key].get("evidence")
        if not proof:
            return False
        for item in proof:
            pos = item["byteOffset"]
            if (item["file"] != site.file or item["role"] not in {"parameter", "guard", "definition", "return"}
                    or not site.span[0] <= pos["start"] < pos["end"] <= site.span[1]):
                return False

    from .review_scope import _names
    from .scalar import _NUMBER
    names = _names(node, site.language)
    bindings = None
    pending = node.named_children
    while pending:
        part = pending.pop()
        if part in names or part.type in {"comment", "line_comment", "block_comment"}:
            continue
        if changed and changed(part):
            return False
        if part.type == "identifier":
            if bindings is None:
                bindings = inspector._unit(node, site.language).bindings
            if bindings.issues or bindings.declaration(part) is None:
                return False
        elif part.type not in _SCALAR and part.type not in _NUMBER:
            return False
        pending.extend(part.named_children)
    return True


def _local_types(site):
    # A type lookup can depend on a class, a shadowed primitive or an
    # alias even without a call. Keep only entirely local derivations.
    fact = site.facts["types"]
    if fact.get("kind") != "bindings" or site.language in {"go", "rust"}:
        return False
    if not fact["complete"]:
        # A plain, unannotated Python parameter stays untyped. Neither the
        # function nor a local declaration can introduce a type lookup here.
        return (site.language == "python" and site.node.text.count(b":") == 1
                and not site.node.child_by_field_name("return_type"))
    for item in [*fact["bindings"], fact["returnType"]]:
        if item["kind"] in {"custom", "string"}:
            return False
        for proof in item["evidence"]:
            pos = proof["byteOffset"]
            if (proof["file"] != site.file or proof["role"] not in
                    {"declared", "literal", "operator", "return", "initializer"} or
                    not site.span[0] <= pos["start"] < pos["end"] <= site.span[1]):
                return False
    return True
