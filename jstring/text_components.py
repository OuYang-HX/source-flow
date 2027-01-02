"""A text-only helper grammar for structural origin graphs, without value evaluation."""
from .argument_returns import _actual
from .argument_sources import _CALL
from .decision_errors import Exhausted, Unsupported
from .guard_values import UnmodeledCondition
from .name_checks import _ECMA, _TS, _check, _name
from .scalar import _parts as parts
from .ticket_returns import _binding

_NOTE = ("ordinary primitive text and concatenation, no coercion or overloads, "
         "same-file synchronous single-return helpers, single-assignment text locals")
_SHAPE = "expected an ordinary direct helper with text arguments and one text return"
_LANGUAGES = _ECMA | {"java", "python", "go", "c", "cpp", "rust"}


def note(lang):
    if lang in {"c", "cpp", "rust"}:
        from .native_origins import NOTE
        return NOTE
    return _NOTE


def prepare(query):
    lang = query.unit.lang
    if query.accumulators:
        from .accumulator_origins import LANGS
        query.accumulator_state = None
        if lang not in LANGS:
            raise Unsupported("text accumulators unavailable for this language")
    if lang not in _LANGUAGES:
        raise Unsupported("text return components unavailable for this language")
    if lang == "go":
        query.callers.resolver.types._go_builtin(query.file, "string")
        if query.accumulators:
            from .go_builders import slots
            query.go_builders = slots(query)
    if lang == "java" and b"\\u" in query.unit.node.text:
        raise Unsupported("unverified Java Unicode escape")


def bindings(query, target, lang, *, row=None):
    fn = target.unit
    query.spend(1 + fn.child_count)
    if lang == "java":
        mods = fn.child(0)
        _check(mods.type == "modifiers" and any(n.type == "static" for n in parts(mods))
               and b"\\u" not in fn.text, _SHAPE)
    elif lang == "go":
        _check(fn.type == "function_declaration" and fn.parent.type == "source_file", _SHAPE)
        _binding(_name(fn.child_by_field_name("name")), lang)
        for p in target.params:
            _binding(_name(p), lang)
    else:
        _check(fn.type in {"function_definition", "function_declaration"}
               and not any(c.type in {"async", "*"} for c in fn.children), _SHAPE)
        if lang == "python":
            _check(fn.parent.type == "module", _SHAPE)
        else:
            _check(fn.parent.type == "program" or getattr(query,"text_links",None)
                   and fn.parent.type=="export_statement" and fn.parent.parent.type=="program", _SHAPE)
    from .primitive_returns import _body, _hint
    from .text_locals import statements
    try:
        branched = None
        if getattr(query,"branch",None) is not None:
            from .word_return_plan import plan
            branched = plan(query.branch,target,lang)
        if branched is None:
            terminal, prefix = statements(target, lang, _hint)
            value, hints, result = _body(target, lang, terminal)
        else:
            value,hints,result,prefix = branched
    except UnmodeledCondition:
        raise Unsupported(_SHAPE) from None
    allowed = (str,) if lang in _TS | {"java", "go"} else (str, None)
    flags = getattr(query,"flags",False)
    inputs = (*allowed,bool) if flags else allowed
    if flags and result is not None and row is not None:
        row["primitive"] = "boolean" if result is bool else "text"
    _check(result in inputs and all(t in inputs for t in hints)
           and all(t in (str, None) or flags and t is bool for _, _, t in prefix), _SHAPE)
    query.spend(1 + len(prefix))
    return value, {slot: expr for slot, expr, _ in prefix}


def validate_actual(query, owner, node, depth=0):
    """Return whether this argument must be visited to validate nested calls."""
    if depth > 32:
        raise Exhausted("text argument nesting limit exceeded")
    query.spend()
    if node.type in _CALL:
        return True
    if getattr(query,"templates",False):
        from .word_templates import candidate
        if candidate(node,owner.lang):
            return True
    if getattr(query,"flags",False):
        from .word_flags import computed
        if computed(node,owner.lang):
            return True
    if node.type in ("ternary_expression","conditional_expression") and getattr(query,"branch",None):
        _check(node in query.branch.inline,"unconfirmed conditional argument")
        return True
    if node.type == "identifier":
        if query.native_plan is not None:
            _check(node in query.native_plans[owner.node].reads, _SHAPE)
            return False
        _actual(query, owner, node)
        return False
    if node.type == "parenthesized_expression":
        tokens = parts(node)
        _check(len(tokens) == 3 and tokens[0].type == "(" and tokens[2].type == ")", _SHAPE)
        return validate_actual(query, owner, tokens[1], depth + 1)
    if node.type in {"binary_operator", "binary_expression"}:
        tokens = parts(node)
        _check(len(tokens) == 3 and tokens[1].type == "+", _SHAPE)
        left = validate_actual(query, owner, tokens[0], depth + 1)
        right = validate_actual(query, owner, tokens[2], depth + 1)
        return left or right
    kind = query.literal(node,owner.lang)
    _check(kind=="string" or getattr(query,"flags",False) and kind=="boolean", _SHAPE)
    return False
