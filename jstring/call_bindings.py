"""Refine lexical callee names without adding catch slots to data-flow IR."""
from .bindings import Bindings, _ECMA


class CallBindings(Bindings):
    """A direct-call index only needs possible local shadows, not their values."""

    def __init__(self,*args,**kwargs):
        self._catch_names = None
        super().__init__(*args,**kwargs)

    def _catch(self, node):
        """Keep the handler name local. It has no expression initializer."""
        get = node.child_by_field_name
        if self.lang in _ECMA:
            target = get("parameter")
            if target is None:
                return all(c.is_extra or c==get("body") for c in node.named_children)
        elif self.lang=="java":
            formal = next((c for c in node.named_children if c.type=="catch_formal_parameter"),None)
            target = formal and formal.child_by_field_name("name")
        elif self.lang=="cpp":
            params = get("parameters")
            items = [c for c in params.children if not c.is_extra] if params else []
            if len(items)!=3:
                return False
            item = items[1]
            if item.type=="...":
                return True
            if item.type!="parameter_declaration":
                return False
            target = item.child_by_field_name("declarator")
            typ = item.child_by_field_name("type")
            if not typ or typ.type!="primitive_type" or any(
                    c not in (typ,target) and not c.is_extra for c in item.named_children):
                return False
            if not target:
                return True
        else:
            return False
        if not target or target.type!="identifier":
            return False
        if self.lang in _ECMA:
            if self._catch_names is None:
                self._catch_names = set()
            self._catch_names.add(self._name(target))
        self._declare(target,node,node,eligible=False)
        return True

    def _statement(self,node,scope):
        if node.type=="catch_clause" and scope==node and self._catch(node):
            return
        if (self._catch_names and node.type=="variable_declarator"
                and node.parent.type=="variable_declaration"):
            # A var initializer inside a catch can write its same-named
            # handler slot even though the var itself is function-scoped.
            target = node.child_by_field_name("name")
            if target and self._name(target) in self._catch_names:
                name = self._name(target)
                ancestor = scope
                while ancestor is not None and ancestor!=self.body:
                    if ancestor.type=="catch_clause" and (ancestor,name) in self._symbols:
                        self._issues.add("ambiguous catch var initializer")
                        break
                    ancestor = self._parent.get(ancestor)
        super()._statement(node,scope)
