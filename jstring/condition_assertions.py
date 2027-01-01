"""Read only the condition of an explicitly enabled, single-operand assertion."""
from .handle_syntax import call
from .model import children
from .predicates import parts
from .range_program import limit, need


def _rust(node,owner):
    from tree_sitter import Parser
    from .languages import grammar
    need(node.type=="macro_invocation","expected an assert! invocation")
    items = parts(node)
    need(len(items)==3 and items[0].type=="identifier" and items[0].text==b"assert"
         and items[1].type=="!" and items[2].type=="token_tree","expected unqualified assert!")
    group = items[2]
    need(group.text.startswith(b"(") and group.text.endswith(b")"),"expected parentheses")
    limit(owner.end_byte<=262144 and owner.descendant_count<=2048)
    # Parse this one token group as a Rust condition. Preserve the original
    # byte and row coordinates of every operand, including nested calls.
    prefix = b"\n"*owner.start_point.row+b" "*(owner.start_byte-owner.start_point.row)
    raw = bytearray(prefix+owner.text)
    raw[node.start_byte:items[0].end_byte] = b"if    "
    raw[items[1].start_byte] = ord(" ")
    raw[group.end_byte:group.end_byte] = b" {}"
    root = Parser(grammar("rust")).parse(bytes(raw)).root_node
    need(not root.has_error,"cannot parse assertion as a single Rust predicate")
    test = root.named_descendant_for_byte_range(group.start_byte,group.end_byte)
    need(test and test.start_byte==group.start_byte and test.end_byte==group.end_byte
         and test.type=="parenthesized_expression" and test.parent.type=="if_expression"
         and test.parent.child_by_field_name("condition")==test and test.text==group.text,
         "unsupported Rust assertion tokens")
    return test


def condition(node,unit,table):
    lang = unit.lang
    if lang in ("java","python"):
        operands = children(node)
        need(node.type=="assert_statement" and len(operands)==1,"expected a plain assertion without a message")
        return operands[0]
    need(lang in ("c","cpp","rust") and table and "assert" not in table,
         "unconfirmed assertion binding")
    need(node.parent and node.parent.type=="expression_statement" and children(node.parent)==[node],
         "select the standalone assertion call")
    if lang=="rust":
        return _rust(node,unit.node)
    name,args = call(node,lang)
    need(name==b"assert" and len(args)==1,"expected a single assertion operand")
    return args[0]
