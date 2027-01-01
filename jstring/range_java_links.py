"""Explicitly supplied Java static integer helpers, resolved in their own class."""
from .assertion_paths import _ordinary
from .direct_calls import arguments
from .guard_values import UnmodeledCondition
from .handle_syntax import callee
from .java_providers import _unit
from .model import children
from .name_checks import _name
from .range_program import limit, need


class Book:
    def __init__(self,ev,file,owner):
        self.symbols = ev.java_symbols
        limit(self.symbols.declaration_cost<=32768)
        self.checked = set()
        need(self.file_of(owner)==file)
        self._owner(owner)

    def file_of(self,fn):
        need(fn and fn.type=="method_declaration" and fn.parent and fn.parent.parent)
        root = fn.parent.parent.parent
        file = self.symbols.locations.get(root)
        need(file,"missing Java source declaration")
        return file

    def _owner(self,fn):
        owner = self.symbols.owner(self.file_of(fn),fn)
        need(not isinstance(owner,str),"ambiguous Java class")
        root = owner.node.parent
        if root in self.checked:
            return owner
        limit(len(self.checked)<24 and root.end_byte<=262144 and root.descendant_count<=8192)
        try:
            cls,_,_,_ = _unit(root)
            _ordinary(cls,["identifier","class_body"],{"public","final"})
        except UnmodeledCondition:
            need(False,"expected a single ordinary class and explicit imports")
        members = children(cls.child_by_field_name("body"))
        need(cls==owner.node and all(m.type=="method_declaration" for m in members),
             "unconfirmed class initialization or nested members")
        self.checked.add(root)
        return owner

    def resolve(self,owner,node,ids):
        fn,name = callee(node)
        receiver = node.child_by_field_name("object")
        expected = [fn,node.child_by_field_name("arguments")]
        qualifier = None
        if receiver:
            key = _name(receiver)
            need(key not in ids,"a local shadows the declaring type")
            qualifier = key.decode()
            expected.insert(0,receiver)
        need(children(node)==expected,"expected a direct static integer helper")
        target = self.symbols.direct_method(self._owner(owner),qualifier,name.decode())
        need(not isinstance(target,str),"missing, ambiguous or inaccessible Java helper")
        self._owner(target)
        # Lower validates the static modifier, primitive arguments and result.
        return target,name,arguments(node,"java")
