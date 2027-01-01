"""Check a written argument position without resolving or evaluating the call."""

from tree_sitter import Node

from .decision_errors import Exhausted, Unsupported
from .direct_calls import Unresolved, arguments
from .model import children
from .structure import _walk


_SHAPE = "expected one complete positional argument of a plain call"
_WRITES = {"assignment", "assignment_expression", "augmented_assignment", "augmented_assignment_expression",
           "named_expression", "update_expression", "compound_assignment_expr"}


_MEMBER = {"field_access", "member_expression", "selector_expression", "attribute", "field_expression"}
_SEGMENT = {"identifier", "property_identifier", "field_identifier"}


def _receiver(call, fn, args, lang):
    """A dotted observation is never a binding proof for an incoming call."""
    if lang == "java":
        base = call.child_by_field_name("object")
        if (not base or fn.type != "identifier" or children(call) != [base, fn, args]
                or not any(t.type == "." for t in call.children)):
            raise Unsupported(_SHAPE)
    else:
        if children(call) != [fn, args] or fn.type not in _MEMBER:
            raise Unsupported(_SHAPE)
        base = _pair(fn)
    cursor = base
    for _ in range(6):
        if cursor.type == "identifier":
            return base
        if cursor.type not in _MEMBER:
            raise Unsupported(_SHAPE)
        cursor = _pair(cursor)
    raise Exhausted("observation receiver depth exceeded")


def _pair(node):
    tokens = [t for t in node.children if not t.is_extra]
    if len(tokens) != 3 or tokens[1].type != "." or tokens[2].type not in _SEGMENT:
        raise Unsupported(_SHAPE)
    return tokens[0]


def require_argument(node: Node, lang: str, *, bound=False, observe=False, current=False) -> Node | None:
    """Accept the entire argument only, including any grouping parentheses."""
    args = node.parent if isinstance(node, Node) else None
    if not args or args.type not in {"argument_list", "arguments"}:
        raise Unsupported(_SHAPE)
    call = args.parent
    if not call or call.type not in {"call", "call_expression", "method_invocation"}:
        raise Unsupported(_SHAPE)
    if call.descendant_count > 4096 or call.end_byte - call.start_byte > 262144 or call.child_count > 256:
        raise Exhausted("argument selection call limit exceeded")
    fn = call.child_by_field_name("name" if lang == "java" else "function")
    if not fn or call.child_by_field_name("arguments") != args:
        raise Unsupported(_SHAPE)
    receiver = None
    if not bound and (fn.type != "identifier" or children(call) != [fn, args]):
        if current and lang=="java":
            receiver = call.child_by_field_name("object")
            if (not receiver or receiver.type!="this" or fn.type!="identifier"
                    or children(call)!=[receiver,fn,args]):
                raise Unsupported(_SHAPE)
        elif observe:
            receiver = _receiver(call, fn, args, lang)
        else:
            raise Unsupported(_SHAPE)
    try:
        actuals = arguments(call, lang)
    except Unresolved as exc:
        if "limit exceeded" in str(exc):
            raise Exhausted(str(exc)) from None
        raise Unsupported(_SHAPE) from None
    if node not in actuals or any(item.type in _WRITES for item, _ in _walk(args, 4096)):
        raise Unsupported(_SHAPE)
    return receiver
