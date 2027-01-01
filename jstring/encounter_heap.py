"""One top-level Java enhanced for over an explicitly populated container."""
from itertools import permutations

from .decision_errors import Exhausted, Unsupported
from .direct_calls import IndexLimit, Unresolved, _require, parameters
from .indexed_objects import _Indexed
from .indexed_types import Storage, _element, _spelling
from .model import children
from .object_paths import (_Cache, _Capacity, _Frame, _NULL, _REFS, _UNKNOWN, _VOID,
                           _base, _field, _kind, _limit, _name, _stored)
from .structure import SyntaxIndexExhausted, _walk
from .symbols import _modifiers
from .typed_calls import TypedCalls

_SETS = frozenset({"HashSet", "LinkedHashSet"})
_SUPPORTED = _SETS | {"array", "LinkedList", "ArrayList"}
_SHAPE = "expected one enhanced for followed by a top-level observation"
_LOOP = "expected local copies and pure decisions without collection mutation"


class Encounter(_Indexed):
    def storage_type(self, file, hint, *, created=False):
        if hint.type=="generic_type":
            items = children(hint)
            if len(items)==2 and _spelling(items[0]).rpartition(".")[2] in _SETS:
                owner = self.index.owner(file,hint)
                spelling = _spelling(items[0])
                kind = spelling.rpartition(".")[2]
                _require(self.index.is_util_type(owner,spelling,_SETS) and items[1].type=="type_arguments",
                         "unconfirmed standard set declaration")
                args = children(items[1])
                if not args and created:
                    parent = hint.parent.parent
                    _require(parent.type=="variable_declarator" and
                             parent.parent.type=="local_variable_declaration", _SHAPE)
                    info = self.storage_type(file,_field(parent.parent,"type"))
                    _require(info.kind==kind, "unconfirmed diamond type")
                    return info
                _require(len(args)==1,"expected one declared set element")
                element = _element(self.index,owner,args[0],None)
                self.metadata(element)
                if element not in self.identity:
                    body = _field(element.node,"body")
                    self.charge(body.named_child_count)
                    _require(not any(m.type=="method_declaration" and
                                     _name(_field(m,"name")) in {"equals","hashCode"} for m in children(body)),
                             "custom set identity or hashing")
                    self.identity.add(element)
                return Storage(kind,element)
        return super().storage_type(file,hint,created=created)

    def operation(self, frame, node, depth, ref, info, entries, name, args):
        if info.kind not in _SETS:
            return super().operation(frame,node,depth,ref,info,entries,name,args)
        _require(name=="add" and len(args)==1,"expected set insertion")
        value = self.element(frame,args[0],info,depth+1)
        self.charge(1+len(entries))
        if value in entries:
            self.note(frame,node,ref,"duplicate")
            return False
        self.reserve(1)
        entries.append(value)
        self.note(frame,node,ref,"insert")
        return True

    def method(self, file, node):
        if node != self.entry:
            return super().method(file,node)
        _limit(node.descendant_count <= 1536,"iteration method size exceeded")
        self.charge(node.descendant_count)
        unit = self.flow.unit_for(node,"java")
        params = parameters(node,"java")
        _require(not node.has_error and not _modifiers(node).intersection({"synchronized","native","abstract"})
                 and not node.child_by_field_name("type_parameters") and not unit.bindings.issues
                 and not unit.ir.reasons and len(unit.ir.slots)<=64
                 and tuple(unit.ir.params)==params and len(params)<=16,_SHAPE)
        for part,_ in _walk(_field(node,"body"),1536):
            _require(part.type not in {"cast_expression","instanceof_expression","lambda_expression",
                                       "class_declaration","method_reference"}, "unmodelled iteration operand")
            if part.type=="identifier":
                _name(part)
        return self.metadata(self.index.owner(file,node)),unit,params

    def step(self, frame, stmt):
        self.charge()
        if stmt.type=="local_variable_declaration":
            _require(_field(stmt,"type").text!=b"var","expected explicit local type")
            for var in stmt.children_by_field_name("declarator"):
                ident = _field(var,"name")
                value = var.child_by_field_name("value")
                _require(frame.binding(ident)==ident,"unconfirmed local")
                if value:
                    frame.values[ident] = _stored(_kind(ident),self.expr(frame,value))
                else:
                    frame.values.pop(ident,None)
            return
        parts = children(stmt)
        _require(stmt.type=="expression_statement" and len(parts)==1,_SHAPE)
        expr = parts[0]
        if expr.type=="method_invocation":
            self.expr(frame,expr)
            return
        _require(expr.type=="assignment_expression" and _field(expr,"operator").type=="=", _LOOP)
        target = _field(expr,"left")
        slot = frame.binding(target)
        _require(target.type=="identifier" and slot is not None, _LOOP)
        value = self.expr(frame,_field(expr,"right"))
        _require(value is not _VOID, _LOOP)
        frame.values[slot] = _stored(_kind(slot),value)

    def body(self, frame, stmt, depth=0):
        _limit(depth<=16,"encounter decision depth exceeded")
        self.charge()
        if stmt.type=="block":
            for child in children(stmt):
                action = self.body(frame,child,depth+1)
                if action:
                    return action
        elif stmt.type=="if_statement":
            flag = self.expr(frame,_field(stmt,"condition"))
            _require(type(flag) is bool,"unconfirmed iteration condition")
            selected = stmt.child_by_field_name("consequence" if flag else "alternative")
            if selected:
                return self.body(frame,selected,depth+1)
        elif stmt.type in ("break_statement","continue_statement"):
            _require(not children(stmt), _LOOP)
            return stmt.type
        else:
            self.step(frame,stmt)

    def orders(self, frame, loop):
        expr,variable = _field(loop,"value"),_field(loop,"name")
        _require(expr.type=="identifier" and frame.binding(variable)==variable,_LOOP)
        ref = self.expr(frame,expr)
        _require(ref in self.heap, "unknown traversal receiver")
        info,entries = self.heap[ref]
        _require(isinstance(info,Storage) and info.kind in _SUPPORTED
                 and info.compatible(self.signature(frame,expr)), "unsupported traversal container")
        element = _element(self.index,frame.owner,_field(loop,"type"),None)
        _require(info.element==element and not loop.child_by_field_name("dimensions"),
                 "expected exact iteration element type")
        self.note(frame,expr,ref,"iteration")
        self.containers.add(info.kind)
        self.current_kind = info.kind
        if info.kind=="HashSet":
            _limit(len(entries)<=4,"set encounter order limit exceeded")
            return permutations(entries)
        _limit(len(entries)<=32,"ordered traversal length limit exceeded")
        return (tuple(entries),)

    def object_rows(self, file, unit, params, block, flags, visible):
        statements = children(_field(unit.node,"body"))
        selected = unit.ir.nodes[block]
        _require(selected in statements,_SHAPE)
        region = statements[:statements.index(selected)+1]
        loops = [i for i,s in enumerate(region) if s.type=="enhanced_for_statement"]
        _require(len(loops)==1 and loops[0]<len(region)-1,_SHAPE)
        index = loops[0]
        loop = region[index]
        body,variable = _field(loop,"body"),_field(loop,"name")
        for part,_ in _walk(body,1536):
            _require(part.type not in {"method_invocation","object_creation_expression","field_access",
                                       "array_access","array_creation_expression","update_expression",
                                       "for_statement","enhanced_for_statement","while_statement","do_statement",
                                       "throw_statement","try_statement","return_statement","labeled_statement",
                                       "switch_expression","synchronized_statement","assert_statement"}, _LOOP)
            if part.type=="assignment_expression":
                _require(_field(part,"left").type=="identifier" and part.parent.type=="expression_statement",
                         _LOOP)
        paths = []
        self.active.add(unit.node)
        owner = self.index.owner(file,unit.node)
        for mask in range(1<<len(flags)):
            self.heap, self.slots, self.invocations = {},0,0
            env = dict.fromkeys(params,_UNKNOWN)
            env.update({p:bool(mask & 1<<i) for i,p in enumerate(flags)})
            prefix = _Frame(file,owner,unit,None,(),env)
            for stmt in region[:index]:
                self.step(prefix,stmt)
            orders = self.orders(prefix,loop)
            heap,slots,invocations = self.heap,self.slots,self.invocations
            for order in orders:
                _limit(len(paths)<64,"encounter path limit exceeded")
                self.charge(1+len(heap)+slots+len(env))
                self.heap = {r:(t,v.copy()) for r,(t,v) in heap.items()}
                self.slots,self.invocations = slots,invocations
                current = _Frame(file,owner,unit,None,(),env.copy())
                visited = []
                for item in order:
                    current.values[variable] = item
                    visited.append(None if item is _NULL else self.allocations[item][0])
                    if self.body(current,body)=="break_statement":
                        break
                current.values.pop(variable,None)
                for stmt in region[index+1:]:
                    self.step(current,stmt)
                ids = [self.allocations[current.values[d]][0] if isinstance(current.values.get(d),_REFS)
                       else None for d,_ in visible]
                paths.append(dict(mask=mask,objects=ids,visited=visited,container=self.current_kind))
        self.active.remove(unit.node)
        return paths

    def describe(self,file,node,unit):
        self.entry, self.identity, self.containers = unit.node, set(), set()
        result = super().describe(file,node,unit)
        result.update(scope="iteration", container=next(iter(self.containers)) if len(self.containers)==1 else "mixed")
        result["assumptions"].append("default identity equality and hashing, all permitted set iteration orders")
        return result


def describe(flow,file,node,unit,*,contract):
    result = dict(_base(node),scope=contract,status="unsupported",accesses=[])
    try:
        _require(unit and unit.lang=="java" and isinstance(flow.resolver,TypedCalls), _SHAPE)
        _limit(unit.node.descendant_count<=1536,"iteration method size exceeded")
        _require(unit.node.type=="method_declaration" and any(
            s.type=="enhanced_for_statement" for s in children(_field(unit.node,"body"))),_SHAPE)
        return Encounter(flow,_Cache()).describe(file,node,unit)
    except (IndexLimit,_Capacity,SyntaxIndexExhausted,Exhausted,RecursionError) as exc:
        result.update(status="exhausted", reasons=[str(exc) or "iteration budget exceeded"])
    except (Unresolved,Unsupported) as exc:
        result.update(reasons=[str(exc) or "unresolved encounter"])
    return result
