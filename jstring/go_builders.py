"""Prove a zero-value strings.Builder declaration before modeling its methods."""
from .decision_errors import Exhausted, Unsupported
from .go_packages import import_name
from .model import children
from .scalar import _parts as parts

_SHAPE = "expected unshadowed local Go strings.Builder storage"


def imported_name(declaration):
    """The linked model accepts only a single standard strings import."""
    specs = children(declaration)
    if len(specs)==1 and specs[0].type=="import_spec_list":
        specs = children(specs[0])
    if len(specs)!=1 or specs[0].type!="import_spec":
        raise Unsupported(_SHAPE)
    alias = specs[0].child_by_field_name("name")
    path = specs[0].child_by_field_name("path")
    if (not path or path.text not in (b'"strings"',b"`strings`")
            or alias and (alias.type!="package_identifier" or alias.text in (b"_",b"int",b"string"))):
        raise Unsupported(_SHAPE)
    return alias.text if alias else b"strings"


def _imports(query, root, qualifier):
    if root.has_error:
        raise Unsupported(_SHAPE)
    if root.named_child_count > 1024:
        raise Exhausted("Go storage declaration limit exceeded")
    query.spend(1 + root.named_child_count)
    pending = [n for n in children(root) if n.type == "import_declaration"]
    names = set()
    found = False
    while pending:
        entry = pending.pop()
        query.spend(1 + entry.named_child_count)
        if entry.type != "import_spec":
            pending.extend(children(entry))
            continue
        path = entry.child_by_field_name("path")
        alias = entry.child_by_field_name("name")
        if not path or path.end_byte - path.start_byte > 258 or alias and alias.end_byte-alias.start_byte > 128:
            raise Unsupported(_SHAPE)
        value = path.text[1:-1].decode()
        name = import_name(value, alias.text.decode() if alias else None)
        if not name or name in names or name == "string":
            raise Unsupported(_SHAPE)
        names.add(name)
        if value == "strings":
            if found or name != qualifier:
                raise Unsupported(_SHAPE)
            found = True
    index = query.callers.resolver._index("go")
    if not found or query.file not in index.tables or qualifier in index.tables[query.file]:
        raise Unsupported(_SHAPE)


def slots(query):
    """Only these exact declarations can bypass the native scalar type check."""
    unit = query.unit
    builders = set()
    qualifier = None
    locals_ = unit.bindings.locals_in_order()
    for slot, _, _, _ in locals_:
        spec = slot.parent
        if spec.type != "var_spec":
            continue
        hint = spec.child_by_field_name("type")
        if not hint or hint.type != "qualified_type":
            continue
        name = hint.child_by_field_name("name")
        package = hint.child_by_field_name("package")
        stmt = spec.parent
        if (not name or name.text != b"Builder" or not package or package.end_byte-package.start_byte > 128
                or parts(spec) != [slot,hint] or stmt.type != "var_declaration"
                or len(parts(stmt)) != 2 or stmt.parent.type != "statement_list"
                or stmt.parent.parent != unit.node.child_by_field_name("body")):
            raise Unsupported(_SHAPE)
        if qualifier is not None and package.text != qualifier:
            raise Unsupported(_SHAPE)
        qualifier = package.text
        builders.add(slot)
    if builders:
        if any(n.text in (qualifier,b"string") for n, _, _, _ in locals_):
            raise Unsupported(_SHAPE)
        _imports(query, unit.node.parent, qualifier.decode())
    return builders
