"""Replay a finite stack of calls with independent slots over a common object store."""
from dataclasses import dataclass

from .alias_state import Limit, OTHER, State
from .object_sharing import _ASSUMPTIONS, _LANGS, _bounded, _need, assumptions, snapshot
from .range_links import path as checked_path
from .shape_schema import digest


def notes(mode, paired, fields=False):
    scope = ("ordinary direct functions in this module" if mode == "locals" else
             "direct functions in the supplied source snapshot with explicit links")
    extra = ["plain own data fields, no custom accessors, inherited setters or changed built-ins"] if fields else []
    return [*assumptions(_ASSUMPTIONS, paired), scope, *extra,
            "parameters copy references, element writes affect the shared object",
            "fresh allocations per invocation, no dynamic replacement of declarations"]


def _nat(n, size):
    return type(n) is int and 0 <= n < size


def _site(at, scope, file):
    from .review_sharing import _inside, _point
    _need(_point(at, file) and _inside(at, scope), "unconfirmed operation position")


@dataclass(frozen=True, slots=True)
class Ordinal:
    value: int
    leaves: frozenset[int]


class Machine:
    def __init__(self, lang, mode, watch=None):
        self.watch = watch
        self.lang, self.mode = lang, mode
        self.heap, self.sizes = State([]), {}
        self.calls, self.records, self.views, self.fields = [], [], {}, {}
        self.remaining, self.decisions = 768, []
        self.ordinals, self.used = {}, set()

    def scalar(self, op):
        if "ordinal" not in op:
            return OTHER
        _need(_nat(op["ordinal"], 128))
        return Ordinal(op["ordinal"], frozenset([id(op)]))

    def number(self, left, right, sign):
        _need(sign in ("+", "-") and all(x == OTHER or isinstance(x, Ordinal) for x in (left, right)),
              "expected numeric operands")
        if left == OTHER or right == OTHER:
            return OTHER
        # Stay in the common nonnegative range, including narrow integer types.
        result = left.value + right.value if sign == "+" else left.value - right.value
        if not _nat(result, 128):
            return OTHER
        return Ordinal(result, left.leaves | right.leaves)

    def put(self, owner, key, value):
        # Reference bitsets and scalar facts have independent representations.
        if isinstance(value, Ordinal):
            self.ordinals[owner, key] = value
            value = OTHER
        else:
            self.ordinals.pop((owner, key), None)
        _need(value == OTHER or value in self.sizes, "expected a number or container element")
        self.heap.put(owner, key, value, 0, 0)

    def redact(self, body):
        # Unvisited arms may contain unrelated data, too. Keep only leaves
        # consumed by this row's indices, branch decisions or equality proof.
        stack = [body]
        while stack:
            op = stack.pop()
            if type(op) is dict:
                if "ordinal" in op and id(op) not in self.used:
                    del op["ordinal"]
                stack.extend(op.values())
            elif type(op) is list:
                stack.extend(op)

    def new(self, items, at, number):
        _bounded(len(self.records) < 64 and len(items) <= 64)
        _need(self.lang != "go" or items)
        bit = 1 << (len(self.records) + 3)
        self.records.append(dict(kind="allocation", frame=number, line=at["line"], byteOffset=at["byteOffset"]))
        self.sizes[bit] = len(items)
        for i, value in enumerate(items):
            self.put(bit, str(i), value)
        return bit

    def read(self, owner, key):
        if (owner, key) in self.ordinals:
            return self.ordinals[owner, key]
        value = self.heap.get(owner, key)
        _need(value in self.sizes or value == OTHER)
        return value

    def elements(self, owner):
        _need(owner in self.sizes and owner not in self.fields, "expected a known array to copy")
        return [self.read(*self.cell(owner, i)) for i in range(self.sizes[owner])]

    def cell(self, owner, index):
        _need(owner in self.sizes and owner not in self.fields and _nat(index, self.sizes[owner]),
              "unconfirmed element position")
        backing, offset = self.views.get(owner, (owner, 0))
        return backing, str(offset+index)


class Frame:
    def __init__(self, vm, body, file, stack, args=None, controlled=False):
        self.controlled = controlled
        from .review_sharing import _point
        self.vm, self.body, self.file = vm, body, file
        self.number, self.scope = len(vm.calls), body["scope"]
        _need(_point(self.scope, file))
        key = (file, self.scope["byteOffset"]["start"])
        _need(key not in stack, "recursive sharing helper")
        _bounded(len(stack) < 8)
        self.stack = stack + (key,)
        self.decls, params = body["declarations"], body["parameters"]
        _need(type(self.decls) is list and type(params) is list)
        _bounded(len(self.decls) <= 96 and len(params) <= 8)
        for point in self.decls:
            _site(point, self.scope, file)
        _need(all(_nat(slot, len(self.decls)) for slot in params) and len(set(params)) == len(params))
        self.env = {}
        self.allocations = set()
        if args is not None:
            _need(len(args) == len(params), "arity mismatch")
            self.env.update(zip(params, args, strict=True))

    def invoke(self, op, depth, used):
        vm, callee = self.vm, op["callee"]
        actual = op["arguments"]
        _need(type(actual) is list and len(actual) <= 8)
        values = [self.term(x, depth+1) for x in actual]
        _bounded(len(vm.calls) < 32)
        target, edge = self.file, {}
        if vm.mode == "snapshot":
            target = checked_path(callee["file"])
            edge = dict(sourceFile=self.file, targetFile=target)
        else:
            _need("file" not in callee)
        vm.calls.append(dict(caller=self.number, site=op["at"], target=callee["scope"], **edge))
        role = False
        if vm.watch:
            role = vm.watch.enter(op, vm.calls[-1], self.controlled)
        child = Frame(vm, callee, target, self.stack, values, role)
        returned = child.run(depth + 1)
        if returned is not None:
            _need(not used or returned[0] is not None, "missing helper result on selected branch")
            return returned[0]
        if "result" in callee:
            return child.term(callee["result"], depth+1)
        _need(not used, "expected a helper result")

    def allocate(self, items, at):
        key = at["byteOffset"]["start"]
        # A chain such as rows.copy().copy() starts twice at one byte.
        span = (key, at["byteOffset"]["end"])
        _need(span not in self.allocations)
        self.allocations.add(span)
        return self.vm.new(items, at, self.number)

    def ordinal(self, term, depth):
        number = self.term(term, depth+1)
        _need(isinstance(number, Ordinal), "unresolved array index")
        self.vm.used.update(number.leaves)
        return number.value

    def cell(self, op, depth, *, write=False):
        owner = self.term(op["base"], depth+1)
        if "field" in op:
            key = op["field"]
            _need("index" not in op and _nat(key, 128) and owner in self.vm.fields, "expected a record")
            if write:
                # A JS RHS can itself create fields. Assign their storage positions
                # only once the entire RHS has run.
                return owner, None
            _need(key in self.vm.fields[owner], "unconfirmed record field")
            return owner, str(self.vm.fields[owner].index(key))
        index = op["index"]
        if type(index) is dict:
            index = self.ordinal(index, depth)
        return self.vm.cell(owner, index)

    def term(self, op, depth):
        self.vm.remaining -= 1
        _bounded(self.vm.remaining >= 0 and depth <= 24)
        at, kind = op["at"], op["op"]
        _site(at, self.scope, self.file)
        if kind == "load":
            slot = op["slot"]
            _need(_nat(slot, len(self.decls)) and slot in self.env, "open helper binding")
            return self.env[slot]
        if kind in ("logic", "boolean"):
            from .sharing_guards import evaluate
            return evaluate(self, op, depth)
        if kind == "scalar":
            return self.vm.scalar(op)
        if kind == "record":
            from .sharing_fields import evaluate
            return evaluate(self, op, depth)
        if kind == "length":
            owner = self.term(op["base"], depth+1)
            _need(owner in self.vm.sizes and (self.vm.lang == "python" or owner not in self.vm.fields),
                  "expected a known array length")
            return Ordinal(self.vm.sizes[owner], frozenset())
        if kind == "arithmetic":
            left, right = (self.term(op[key], depth+1) for key in ("left", "right"))
            if (self.vm.lang == "python" and op["sign"] == "+" and left in self.vm.sizes
                    and right in self.vm.sizes):
                return self.allocate(self.vm.elements(left) + self.vm.elements(right), at)
            return self.vm.number(left, right, op["sign"])
        if kind == "view":
            from .sharing_views import evaluate
            return evaluate(self, op, depth)
        if kind == "mutate":
            from .sharing_collections import mutate
            return mutate(self, op, depth, used=True)
        if kind in ("copy", "concat", "spread"):
            from .sharing_collections import evaluate
            return evaluate(self, op, depth)
        if kind == "new":
            _need(type(op["items"]) is list)
            return self.allocate([self.term(x, depth+1) for x in op["items"]], at)
        if kind == "get":
            return self.vm.read(*self.cell(op, depth))
        _need(kind == "call")
        return self.invoke(op, depth, True)

    def run(self, depth, stop=None, *, rows=None):
        steps = self.body["steps"] if rows is None else rows
        _need(type(steps) is list)
        _bounded(len(steps) <= 256)
        last = self.scope["byteOffset"]["start"]
        for op in steps:
            self.vm.remaining -= 1
            _bounded(self.vm.remaining >= 0 and depth <= 24)
            _site(op["at"], self.scope, self.file)
            at = op["at"]["byteOffset"]
            _need(last <= at["start"] and (stop is None or at["end"] <= stop))
            last = at["end"]
            if op["op"] == "branch":
                from .sharing_guards import choose
                returned = choose(self, op, depth, stop)
                if returned is not None:
                    return returned
            elif op["op"] == "exit":
                _need(self.number != 0)
                return (self.term(op["value"], depth+1) if op["value"] is not None else None,)
            elif op["op"] == "call":
                self.invoke(op, depth, False)
            elif op["op"] == "mutate":
                from .sharing_collections import mutate
                mutate(self, op, depth, used=False)
            elif op["op"] == "mark":
                _need(self.vm.watch is not None and self.number == 0)
                self.vm.watch.mark(self.vm, self.term(op["value"], depth+1), op["at"])
            elif op["op"] == "bind":
                slot = op["slot"]
                _need(_nat(slot, len(self.decls)))
                self.env[slot] = self.term(op["value"], depth)
            else:
                _need(op["op"] == "put")
                # Python evaluates the RHS before the target. Java and JS
                # evaluate the array and index first. In Go both are pure.
                if self.vm.lang == "python":
                    value = self.term(op["value"], depth)
                cell = self.cell(op, depth, write=True)
                if self.vm.lang != "python":
                    value = self.term(op["value"], depth)
                if cell[1] is None:
                    from .sharing_fields import destination
                    cell = destination(self.vm, cell[0], op["field"])
                _need(int(cell[1]) < self.vm.sizes[cell[0]], "array resized during assignment")
                if self.vm.watch:
                    self.vm.watch.put(self, op["at"], *cell)
                self.vm.put(*cell, value)


def prepare(f, lang, file, *, mode, watch=None, redact=False, infix=False):
    body = f["helperTrace"]
    _need(lang in _LANGS and mode in ("locals", "snapshot") and body["scope"] == f["scope"])
    _need((mode == "snapshot" and checked_path(body["file"]) == file)
          or (mode == "locals" and "file" not in body))
    vm = Machine(lang, mode, watch)
    outer = Frame(vm, body, file, ())
    if "inputs" in body:
        from .sharing_guards import initialize
        initialize(outer, body["inputs"])
    _need(outer.run(0, f["site"]["byteOffset"]["start"]) is None)
    args = body["values"]
    _need(type(args) is list and 1 <= len(args) <= 8)
    sites = body["sites"]
    _need(type(sites) is list and len(sites) == len(args))
    end = 0
    for site, arg in zip(sites, args, strict=True):
        if infix:
            from .review_sharing import _point
            a, b = f["site"]["byteOffset"], site["byteOffset"]
            _need(_point(site, file) and site["line"] >= f["site"]["line"]
                  and a["start"] <= b["start"] < b["end"] <= a["end"])
        else:
            _site(site, f["site"], file)
        span, term = site["byteOffset"], arg["at"]["byteOffset"]
        _need(end <= span["start"] <= term["start"] < term["end"] <= span["end"])
        end = span["end"]
    values = [outer.term(x, 0) for x in args]
    if redact:
        vm.redact(body)
    return vm, outer, values


def replay(f, lang, file, *, redact=False):
    vm, outer, values = prepare(f, lang, file, mode=f["helpers"], redact=redact)
    body = outer.body
    args, sites = body["values"], body["sites"]
    pick = f.get("argument", 0)
    _need(_nat(pick, len(values)) and (f["selection"] == "argument" or len(args) == 1))
    _need(sites[pick] == f["value"])
    if "originArgument" in f:
        _need("originSlot" not in body and f["argumentCount"] == len(values)
              and sites[f["originArgument"]] == f["origin"])
        origin = values[f["originArgument"]]
    else:
        slot = body["originSlot"]
        _need(_nat(slot, len(outer.decls)) and slot in outer.env and outer.decls[slot] == f["origin"],
              "unconfirmed origin binding")
        origin = outer.env[slot]
    if vm.views:
        from .sharing_views import describe
        graph = describe(vm, origin, values[pick])
    else:
        graph = snapshot(vm.heap, origin, values[pick], vm.sizes, vm.records)
    if vm.decisions:
        graph["decisions"] = vm.decisions
    if vm.fields:
        graph["records"] = len(vm.fields)
    return dict(**graph, comparison="absent" if graph["relation"] == "separate" else "present", calls=vm.calls)


def verified(f, lang, file):
    try:
        _need(f["evidenceTag"] == digest({k:v for k,v in f.items() if k != "evidenceTag"}))
        proof = replay(f, lang, file)
        return all(digest(f[k]) == digest(v) for k,v in proof.items())
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, RecursionError, Limit):
        return False
