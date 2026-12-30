"""Lexical Java receivers for the optional integral observation.

A type in a declaration is resolved as a type. A simple name before a
method call may instead denote a local variable or a parameter (JLS 6.5.2).
A field or an unmodelled binding must not silently become a class name.
"""
from __future__ import annotations

from .direct_calls import IndexLimit, Unresolved, _CACHE_LIMIT, _require, arguments
from .domain import Step
from .inferred_constraints import ApplicationCalls, InferredFlow, _Bounds, _LinearSteps, _unwrap
from .receiver_types import Classes, components, simple
from .symbols import Owner, _modifiers


def _write(bindings,read,decl):
    """Most recent definitely executed plain assignment in the same block.

    A conditional or embedded write between it and the use invalidates it.
    Follow aliases at the original read offset, never at the eventual call.
    """
    _,_,_,stores = next(r for r in bindings.references() if r[0]==decl)
    previous = [s for s in stores if s.start_byte<read.start_byte]
    if not previous:
        return None
    last = max(previous,key=lambda s:s.start_byte)
    if last==decl:
        parent = decl.parent
        statement = parent.parent
        rhs = parent.child_by_field_name("value")
    else:
        expr = last.parent
        _require(expr.type=="assignment_expression" and expr.child_by_field_name("left")==last
                 and expr.child_by_field_name("operator").type=="=",
                 "expected an ordinary reference assignment")
        statement = expr.parent
        _require(statement.type=="expression_statement","embedded receiver assignment")
        rhs = expr.child_by_field_name("right")
    _require(rhs and statement.end_byte<=read.start_byte and statement.parent.type=="block",
             "uncertain receiver initialization")
    cursor = read
    for _ in range(96):
        if cursor==statement.parent:
            return rhs
        _require(cursor and cursor.type not in {"while_statement","for_statement","do_statement",
                 "enhanced_for_statement","switch_expression","try_statement"},
                 "receiver assignment may be bypassed")
        cursor = cursor.parent
    raise Unresolved("receiver scope limit exceeded")


class _Site:
    """A compile-time receiver, and a separate optional exact runtime class."""

    def __init__(self,resolver,file,index,owner,receiver):
        self.index,self.resolver,self.file,self.owner = index,resolver,file,owner
        self.types = resolver.classes
        self.proof = {Step(file,receiver,"receiver")}
        self.value,self.null = True,False
        self.allocated = None
        member = owner._member
        _require(member and member.type in {"method_declaration","constructor_declaration"}
                 and not member.child_by_field_name("type_parameters")
                 and owner.node not in index._inherited and not index._incomplete,
                 "incomplete or unsupported receiver scope")
        type_info = resolver.types
        type_info._java_index()
        self.locals = type_info._locals(member,"java")
        _require(not self.locals.issues,"uncertain lexical receiver")
        subject = _unwrap(receiver)
        self.proof.add(Step(file,subject,"receiver"))
        if subject.type=="identifier" and not self.locals.declaration(subject):
            name = simple(subject)
            _require(name not in index._member_bindings(owner)[1],"ambiguous pattern variable")
            if (owner.node,name) in index._fields:
                self.target = self._field(owner,subject,static="static" in _modifiers(member))
            else:
                _require(subject==receiver,"expected a value in parentheses")
                self.target = self.types.declared(owner,subject)
                self.value = False
        elif subject.type=="field_access":
            _require(subject.child_count<=16,"complex field receiver")
            obj,field = subject.child_by_field_name("object"),subject.child_by_field_name("field")
            if obj and obj.type=="this":
                _require("static" not in _modifiers(member),"this in a static context")
                self.target = self._field(owner,field,static=False)
            else:
                parts = components(subject)
                first = simple(parts[0])
                _require(not self.locals.declaration(parts[0]) and (owner.node,first) not in index._fields
                         and first not in index._member_bindings(owner)[1],"uncertain dotted receiver")
                if self.types.index._candidates(owner,first):
                    cls = self.types.lookup(owner,parts[:-1])
                    _require(cls.node not in index._inherited,"inherited field qualifier")
                    self.target = self._field(cls,field,static=True)
                else:
                    _require(receiver==subject,"expected an expression name")
                    self.target = self.types.lookup(owner,parts)
                    self.value = False
        else:
            self.target = self._local(subject)
        cls = self.target.node
        location = self.resolver._locations[cls.parent]
        self.proof.add(Step(location,cls.child_by_field_name("name"),
                            "receiver class" if self.value else "receiver declaration"))

    def _field(self,cls,node,static):
        self.proof.add(Step(self.file,node,"receiver"))
        fields = self.index._fields.get((cls.node,simple(node)),())
        _require(len(fields)==1,"unresolved or ambiguous field")
        field, = fields
        statement = field.parent
        mods = _modifiers(statement)
        _require((not static or "static" in mods) and not field.child_by_field_name("dimensions")
                 and statement.type=="field_declaration","unsupported receiver field")
        if denied:=self.index._access(self.owner,cls,mods):
            raise Unresolved(denied)
        location = self.resolver._locations[cls.node.parent]
        hint = statement.child_by_field_name("type")
        self.proof.add(Step(location,field.child_by_field_name("name"),"receiver declaration"))
        self.proof.add(Step(location,hint,"receiver type"))
        origin = self.types.declared(cls,hint)
        # A mutable field has a compile-time type, not an immutable allocation.
        # A normal instance call is conditional on reaching it with a non-null value.
        initial = field.child_by_field_name("value")
        if "final" in mods and initial:
            initial = _unwrap(initial)
            if initial.type=="null_literal":
                self.null = True
            elif initial.type=="object_creation_expression":
                self.allocated = self.types.created(cls,initial)
                _require(origin in self.types.chain(self.allocated),"unrelated field allocation")
                self.proof.add(Step(location,initial,"receiver allocation"))
        return origin

    def _local(self,node):
        declared = []
        for _ in range(16):
            node = _unwrap(node)
            if node.type=="object_creation_expression":
                self.allocated = self.types.created(self.owner,node)
                self.proof.add(Step(self.file,node,"receiver allocation"))
                declared.append(self.allocated)
                break
            if node.type in {"method_invocation","null_literal"}:
                _require(declared and not implicit,"unknown receiver initializer type")
                self.null = node.type=="null_literal"
                self.proof.add(Step(self.file,node,"receiver initializer"))
                break
            simple(node)
            decl = self.locals.declaration(node)
            _require(decl and decl!=node and decl.end_byte<=node.start_byte,
                     "unresolved local receiver")
            self.proof.add(Step(self.file,decl,"receiver declaration"))
            slot = decl.parent
            parameter = slot.type=="formal_parameter"
            _require((parameter or slot.type=="variable_declarator"
                      and slot.parent.type=="local_variable_declaration")
                     and not slot.child_by_field_name("dimensions"),"unsupported receiver declaration")
            hint = (slot if parameter else slot.parent).child_by_field_name("type")
            implicit = not parameter and hint and hint.type=="type_identifier" and simple(hint)=="var"
            if not implicit:
                declared.append(self.types.declared(self.owner,hint))
                self.proof.add(Step(self.file,hint,"receiver type"))
            if parameter and self.locals.unchanged_parameter(node):
                break
            initial = self.locals.initializer(node)
            if not initial:
                initial = _write(self.locals,node,decl)
                if not initial and parameter:
                    break
                _require(initial and not implicit,"unproved local receiver")
            _require(initial.end_byte<=node.start_byte,"late receiver initializer")
            self.proof.add(Step(self.file,initial,"receiver origin"))
            node = initial
        else:
            raise Unresolved("receiver alias limit exceeded")
        _require(declared and all(base in self.types.chain(sub)
                                  for base,sub in zip(declared,declared[1:])),
                 "incompatible receiver types")
        return declared[0]

    def group(self,name):
        return self.target,self.types.methods(self.target,name)

    def check(self,method):
        selected = self.types.dispatch(self.owner,self.target,self.allocated,method,
                                       value=self.value,null=self.null)
        if selected!=method:
            self.proof.add(Step(self.resolver._locations[method.parent.parent.parent],method,
                                "compile-time method"))
        return selected


def _ref_type(classes, owner, bindings, expr):
    """Check the local's static type and an optional single narrowing cast."""
    expr = _unwrap(expr)
    target = None
    if expr.type == "cast_expression":
        hints = expr.children_by_field_name("type")
        value = expr.child_by_field_name("value")
        _require(len(hints) == 1 and value, "unsupported reference cast")
        target = classes.declared(owner, hints[0])
        expr = _unwrap(value)
    _require(expr.type == "identifier", "expected a local reference argument")
    name = bindings.declaration(expr)
    _require(name and name.end_byte <= expr.start_byte, "missing local reference binding")
    parent = name.parent
    _require(not parent.child_by_field_name("dimensions"), "unsupported array argument")
    if parent.type == "variable_declarator":
        initial = parent.child_by_field_name("value")
        _require(initial and initial.end_byte <= expr.start_byte, "unproved local argument")
        parent = parent.parent
    _require(parent.type in {"local_variable_declaration", "formal_parameter"},
             "unsupported local argument")
    declared = classes.declared(owner, parent.child_by_field_name("type"))
    if target is None:
        return declared
    _require(declared in classes.chain(target) or target in classes.chain(declared),
             "unrelated cast types")
    return target


class _Lexical:
    _java_receivers = ApplicationCalls._java_receivers | {"parenthesized_expression"}

    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.origins = {}
        self.classes = None

    def _select(self, file, node, query, source, choices):
        try:
            return super()._select(file, node, query, source, choices)
        except IndexLimit:
            raise
        except Unresolved:
            # The integral overload solver cannot identify a declared subtype
            # in a reference conversion. Check that narrow case separately.
            if len(choices) != 1 or not self.classes:
                raise
            method = choices[0]
            formal = self._signature(source, method)
            if (not formal or len(formal) > 16 or method.child_by_field_name("type_parameters")
                    or "static" not in _modifiers(method)):
                raise
            hints = [p.parent.child_by_field_name("type") for p in formal]
            if any(not t or t.type not in {"type_identifier", "scoped_type_identifier"}
                   or p.parent.child_by_field_name("dimensions") for t, p in zip(hints, formal)):
                raise
            actual = arguments(node, "java")
            _require(len(formal) == len(actual), "argument count mismatch")
            index = self.types._java_index()
            caller = index.owner(file, node)
            dest = index.owner(source, method)
            _require(isinstance(caller, Owner) and isinstance(dest, Owner) and caller._member
                     and not caller._member.child_by_field_name("type_parameters")
                     and not caller.node.child_by_field_name("type_parameters")
                     and not dest.node.child_by_field_name("type_parameters"), "unknown argument scope")
            bindings = self.types._locals(caller._member, "java")
            _require(not bindings.issues, "uncertain argument binding")
            for arg, hint in zip(actual, hints, strict=True):
                wanted = self.classes.declared(dest, hint)
                given = _ref_type(self.classes, caller, bindings, arg)
                _require(wanted in self.classes.chain(given), "unconfirmed reference conversion")
            return method

    def _java_method(self,file,node,index,owner,receiver,name):
        if self.classes is None:
            self.classes = Classes(index)
        site = None
        if receiver is not None and receiver.type!="this":
            site = _Site(self,file,index,owner,receiver)
        selected = super()._java_method(file,node,index,owner,receiver,name,qualified=site)
        if not isinstance(selected,str):
            self.classes.check_body(selected)
            if site and len(self.origins)<_CACHE_LIMIT:
                self.origins[file,node] = frozenset(site.proof)
        return selected


class _Steps(_Lexical,_LinearSteps):
    pass


class ReceiverCalls(_Lexical,ApplicationCalls):
    def _linear_steps(self):
        steps = _Steps(self.ev,max_nodes=self._max_nodes,unit_for=self._unit_for)
        steps.origins = self.origins
        return steps


class _Observer(_Bounds):
    def call(self,node):
        value = super().call(node)
        origins = self.flow.owner.resolver.origins.get((self.file,node))
        if origins and any(s.node==node and s.role=="call" for s in value.steps):
            self.flow.budget.spend(len(origins))
            return value.via(origins)
        return value


class ReceiverFlow(InferredFlow):
    interpreter = _Observer
