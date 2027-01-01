"""Strong updates for typed references among verified local Java records.

Bindings retain the target object as it was at assignment time. No traversal of
the entire heap is required, including when a reference points back to its owner.
"""
from .argument_sources import _at
from .decision_errors import Exhausted
from .guards import _strip
from .model import children
from .operand_cells import _need


def _parts(node):
    pair = children(node)
    _need(node.type == "field_access" and len(pair) == 2 and pair[1].type == "identifier",
          "expected a plain record path")
    return _strip(pair[0]), pair[1].text.decode()


def _type(record, key):
    _need(key in record.declared, "unresolved record field")
    return record.declared[key][1]


def _check_type(target, expected):
    _need(target.site.child_by_field_name("type").text == expected, "unconfirmed record reference type")


class Links:
    def __init__(self, prefix):
        from weakref import proxy
        self.prefix = proxy(prefix)
        self.fields = {}
        self.aliases = {}
        self.written = {}

    def resolve(self, node):
        """Walk only the demanded receiver. No speculative merging on unknown references."""
        node = _strip(node)
        path = []
        while node.type == "field_access":
            if len(path) >= 8:
                raise Exhausted("record path depth exceeded")
            node, key = _parts(node)
            path.append(key)
        _need(node.type == "identifier", "expected a local record name")
        slot = self.prefix.bindings.declaration(node)
        _need(slot in self.prefix.objects, "unknown record receiver")
        record, via = self.prefix.objects[slot]
        steps = self.aliases.get(slot, ())
        for key in reversed(path):
            self.prefix.query.spend()
            _need((record.site, key) in self.fields, "unbound or conditional record link")
            target, step = self.fields[record.site, key]
            steps += (step,)
            if len(steps) > 8:
                raise Exhausted("record alias path exceeded")
            record = target
        return record, via, steps

    def write(self, record, key, value, store, constructor=None):
        if value.type == "object_creation_expression":
            self.prefix.reserve()
            target = self.prefix.initialize(value)
        else:
            target, _, _ = self.resolve(value)
        _check_type(target, _type(record, key))
        file = self.prefix.query.file
        step = dict(owner=_at(file, record.site), allocation=_at(file, target.site),
                    declaration=_at(file, record.declared[key][0]), store=_at(file, store), input=_at(file, value))
        if target.site == value:
            step["created"] = True
        if constructor:
            step["constructor"] = _at(file, constructor)
        self.fields[record.site, key] = target, step

    def update(self, ins):
        a = ins.action
        if a.kind not in ("bind", "store") or not a.value:
            return False
        value = _strip(a.value)
        if a.kind == "store" and a.target.type == "field_access":
            base, key = _parts(a.target)
            owner, _, _ = self.resolve(base)
            if isinstance(_type(owner, key), bytes):
                _need(not a.compound and not ins.conditional, "conditional reference write")
                self.write(owner, key, value, a.target)
                return True
        if a.kind == "bind" and ins.slot is not None:
            history = ()
            if value.type == "identifier":
                history = self.aliases.get(self.prefix.bindings.declaration(value), ())
            elif value.type == "field_access":
                base, key = _parts(value)
                # Class-qualified static inputs are processed by the entry model.
                if base.type == "field_access" or (base.type == "identifier" and
                        self.prefix.bindings.declaration(base) in self.prefix.objects):
                    owner, _, _ = self.resolve(base)
                    if isinstance(_type(owner, key), bytes):
                        _need(not a.compound and not ins.conditional and a.target.type == "identifier")
                        target, _, history = self.resolve(value)
                        self.prefix.objects[ins.slot] = target, a.target
                        self.aliases[ins.slot] = history
                        return True
            self.aliases[ins.slot] = history
        return False

    def capture(self, steps):
        query = self.prefix.query
        query.writer_sites += len(steps)
        if query.writer_sites > 256:
            raise Exhausted("component writer evidence limit exceeded")
        from .inspection import _detach
        return _detach(list(steps))

    def remember(self, item, steps):
        if steps:
            self.written[id(item)] = item, steps

    def writer(self, item):
        _, steps = self.written[id(item)]
        file = self.prefix.query.file
        return dict(kind="record-path", input=_at(file, item[0]), store=_at(file, item[1]),
                    links=self.capture(steps))
