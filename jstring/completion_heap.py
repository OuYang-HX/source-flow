"""Opt-in Java object identities on normally reaching, structured paths."""
from collections import Counter

from . import java_transfers
from .arguments import _at
from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, _require, parameters
from .guard_values import UnmodeledCondition
from .java_heap_exceptions import JavaExceptions
from .java_heap_steps import Steps, _declared, local
from .member_heap import Members
from .model import children
from .object_paths import (_Capacity, _Frame, _Occurrence, _base, _field, _kind, _limit, _name)
from .structure import SyntaxIndexExhausted
from .symbols import _modifiers
from .typed_calls import TypedCalls

_LOOPS = {"for_statement","while_statement","do_statement","enhanced_for_statement"}
_BANNED = {"cast_expression","instanceof_expression","explicit_constructor_invocation","lambda_expression",
           "class_declaration","method_reference","switch_expression","try_with_resources_statement"}


class Completion(JavaExceptions, Steps, Members):
    frame_type = _Frame
    catch_references = False
    banned = _BANNED
    handled_bindings = {"unsupported binding construct: catch_clause"}

    def __init__(self, flow):
        super().__init__(flow)
        self.outcomes, self.transfers, self.worlds = [], [], None

    def event(self, frame, node, role, label):
        self.charge()
        _limit(len(self.transfers)<512,"control evidence limit exceeded")
        self.transfers.append(dict(mask=self.mask,site=_at(frame.file,node),kind=role,detail=label))

    def tick(self, frame, node, iteration):
        self.event(frame,node,"iteration",iteration)

    def context(self, frame, node):
        self.invocations += 1
        _limit(len(frame.context)<12 and self.invocations<=64,"completion call limit exceeded")
        self.sites[node] = frame.file
        return (*frame.context,node)

    def allocate(self, frame, node, depth):
        self.visits[node,frame.context] += 1
        _limit(len(self.heap)<32,"completion heap limit exceeded")
        return super().allocate(frame,node,depth)

    def implicit_outer(self, frame, enclosing):
        # None in the enclosure table records a known lexical link to
        # the unmaterialized entry receiver. Carry the link, never turn
        # it into a heap address that could be dereferenced or compared.
        if (frame.receiver in self.outers and self.outers[frame.receiver] is None
                and self.metadata(frame.owner).enclosing == enclosing):
            return None
        return super().implicit_outer(frame, enclosing)

    def address(self, frame, node):
        return _Occurrence(frame.file,node,frame.context,self.visits[node,frame.context])

    def allocation(self, ref, i, info):
        return dict(super().allocation(ref,i,info),visit=ref.visit)

    def signature(self, frame, node, depth=0):
        if node.type=="identifier" and (decl := frame.binding(node)):
            # The generic inference pass refuses any catch binding. The
            # structured pass checked the declaration and all catch uses.
            self.charge()
            owner = _declared(decl)
            _require(not decl.parent.child_by_field_name("dimensions")
                     and not owner.child_by_field_name("dimensions"),"unsupported array operand")
            return self.parameter_type(frame.file,_field(owner,"type"))
        if node.type=="binary_expression" and _field(node,"operator").type=="+":
            _limit(depth<=16,"excessive arithmetic depth")
            self.charge()
            left = self.signature(frame,_field(node,"left"),depth+1)
            right = self.signature(frame,_field(node,"right"),depth+1)
            _require(left==right and left in {("int",None),("java.lang.String",None)},
                     "unknown addition operand")
            return left
        return super().signature(frame,node,depth)

    def invoke(self, frame, node, depth):
        parsed = self.parse_integer(frame,node)
        if parsed is not NotImplemented:
            return parsed
        base = node.child_by_field_name("object")
        if base is None and frame.receiver in self.heap:
            # Only a known allocation closes virtual dispatch. An observation
            # inside an arbitrary instance method has no such receiver.
            info = self.heap[frame.receiver][0]
            name = _name(_field(node,"name"))
            methods = info.methods.get(name, ())
            if info.owner.node == frame.owner.node and len(methods)==1 and "static" not in _modifiers(methods[0]):
                top = self.index.top(frame.owner)
                _require(not self.index.base.static_competitor(top,name), "ambiguous implicit member")
                return self.call_member(frame,node,depth,info,frame.receiver)
        elif (frame.owner.node.parent.type=="class_body" and base is not None
              and base.type=="identifier" and not frame.binding(base)):
            # The ordinary resolver works at top level. Resolve an explicitly
            # named class there only after excluding fields in the inner class.
            info = self.metadata(frame.owner)
            qualifier = _name(base)
            _require(qualifier not in info.fields and qualifier not in info.shared,
                     "shadowed type qualifier")
            top = self.index.top(frame.owner)
            target = self.index.method_group(top,qualifier,_name(_field(node,"name")))
            _require(not isinstance(target,str) and len(target[1])==1,"unconfirmed qualified static method")
            return self.call_member(frame,node,depth,self.metadata(target[0]),None)
        return super().invoke(frame,node,depth)

    def method(self, file, node):
        if node in self.methods:
            return self.methods[node]
        self.charge(node.descendant_count)
        _limit(node.descendant_count<=1536,"completion method size limit exceeded")
        _require(node.type in ("method_declaration","constructor_declaration") and not node.has_error
                 and not _modifiers(node).intersection({"native","synchronized","abstract"})
                 and not node.child_by_field_name("type_parameters"),"unsupported completion method")
        info = self.metadata(self.index.owner(file,node))
        unit = self.flow.unit_for(node,"java")
        params = parameters(node,"java")
        _require(not unit.bindings.issues-self.handled_bindings
                 and len(params)<=16 and len(unit.ir.slots)<=64 and tuple(unit.ir.params)==params,
                 "unresolved completion locals")
        # Only a frame that resolves lexical catch identities can read
        # the captured reference. Other modes allow direct rethrows only.
        pending = [(_field(node,"body"),frozenset())]
        while pending:
            part,bound = pending.pop()
            _require(part.type not in self.banned,"unsupported object syntax")
            if part.type=="instanceof_expression":
                hint = _field(part,"right")
                _require(hint.type in ("type_identifier","scoped_type_identifier")
                         and children(part)==[_field(part,"left"),hint],"unsupported pattern binding")
            if part.type=="catch_clause":
                parameter = children(part)[0]
                bound = bound | {_name(_field(parameter,"name"))}
            if not self.catch_references and part.type=="identifier" and _name(part) in bound:
                _require(part.parent.type in ("throw_statement","catch_formal_parameter"),
                         "catch aliases support direct rethrow only")
            pending.extend((n,bound) for n in part.named_children)
        self.methods[node] = info,unit,params
        return self.methods[node]

    def run(self, file, method, actuals, receiver, context, *, selected=None):
        info,unit,params = self.method(file,method)
        _require(len(params)==len(actuals),"argument count mismatch")
        env = {p:local(p,v) for p,v in zip(params,actuals,strict=True)}
        frame = self.frame_type(file,info.owner,unit,receiver,context,env)
        self.charge(method.descendant_count)
        body = _field(method,"body")
        if selected is None:
            return java_transfers.run(self,frame,body)
        self.mask += 1
        self.shared,self.outers,self.visits = {},{},Counter()
        state = dict(mask=self.mask,outcome="bypassed")
        try:
            java_transfers.run(self,frame,body,unit.ir.nodes[selected])
        except java_transfers.Observed:
            state.update(outcome="reached")
        except java_transfers.Raised as abrupt:
            state.update(outcome="raised",exception=abrupt.name)
        self.outcomes.append(state)
        return env if state["outcome"]=="reached" else None

    def describe(self, file, node, unit):
        _require(unit.node.type=="method_declaration","expected ordinary Java method")
        _,unit,params = self.method(file,unit.node)
        blocks = unit.ir.selected(node)
        _require(len(blocks)==1,"expected a unique Java statement")
        stmt = unit.ir.nodes[blocks[0]]
        _require(stmt and (stmt==node or stmt.type=="expression_statement" and children(stmt)==[node]),
                 "expected a whole expression or statement")
        ancestor = stmt.parent
        while ancestor and ancestor!=unit.node:
            _require(ancestor.type not in _LOOPS,"select outside a repeated body")
            ancestor = ancestor.parent
        _require(ancestor==unit.node,"different observation owner")
        self.worlds = 1 << sum(_kind(p)=="boolean_type" for p in params)
        report = self.relations(file,node,unit,params,blocks[0])
        report.update(enclosures=self.enclosures,
                      sharedFields=[dict(site=_at(f,n),declaration=_at(t,d),kind="write" if w else "read")
                                    for f,n,t,d,w in self.static_sites])
        return report


def describe(flow, file, node, unit, *, contract):
    result = dict(_base(node),status="unsupported",controlComplete=False,scope=contract)
    query = None
    try:
        _require(unit and unit.lang=="java" and isinstance(flow.resolver,TypedCalls),
                 "expected Java object paths")
        if contract=="cycles":
            from .recursive_heap import Cycles
            query = Cycles(flow)
        else:
            query = Completion(flow)
        result.update(query.describe(file,node,unit),status="solved")
    except (IndexLimit, _Capacity, SyntaxIndexExhausted, Exhausted, RecursionError) as exc:
        result.update(status="exhausted",reasons=[str(exc) or "completion limit exceeded"])
    except (Unsupported, Unresolved, UnmodeledCondition) as exc:
        result.update(reasons=[str(exc) or "unsupported completion"])
    if query and len(query.outcomes)==query.worlds and result["status"]!="exhausted":
        result.update(controlComplete=True,outcomes=query.outcomes,transfers=query.transfers)
        if contract=="cycles":
            from .recursive_heap import NOTE
            result.update(cycles=query.cycles)
            result["assumptions"].append(NOTE)
        result["assumptions"].extend([
            "valid ordinary Java declarations in the supplied snapshot with standard java.lang bindings",
            "independent Boolean inputs, sequential execution, no implicit external or asynchronous failures",
            "explicit standard throws, proven instance field null failures, int arithmetic and bounded integer parsing",
            "only normally reaching rows contribute to object identities, allocations distinguished by visit",
        ])
    return result
