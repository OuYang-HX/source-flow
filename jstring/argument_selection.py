"""Check a written argument position without resolving or evaluating the call."""

from tree_sitter import Node

from .decision_errors import Exhausted, Unsupported
from .direct_calls import Unresolved, arguments
from .model import children
from .structure import _walk


_SHAPE = "expected one complete positional argument of a plain call"
_WRITES = {"assignment", "assignment_expression", "augmented_assignment", "augmented_assignment_expression",
           "named_expression", "update_expression", "compound_assignment_expr"}


def require_argument(node: Node, lang: str, *, bound=False) -> None:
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
    # Only an already resolved incoming edge may have a qualified name.
    if (not fn or call.child_by_field_name("arguments") != args or
            not bound and (fn.type != "identifier" or children(call) != [fn, args])):
        raise Unsupported(_SHAPE)
    try:
        actuals = arguments(call, lang)
    except Unresolved as exc:
        if "limit exceeded" in str(exc):
            raise Exhausted(str(exc)) from None
        raise Unsupported(_SHAPE) from None
    if node not in actuals or any(item.type in _WRITES for item, _ in _walk(args, 4096)):
        raise Unsupported(_SHAPE)
