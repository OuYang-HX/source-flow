"""Primitive operations and simple statements for the Java completion query."""
from . import java_int_domain as jint
from .direct_calls import _require
from .java_transfers import Raised
from .model import children, text
from .object_paths import (_NULL, _REFS, _TEXT, _UNKNOWN, _VOID, _field, _kind, _limit, _name, _stored)
from .predicates import parts

_INTS = {"decimal_integer_literal", "hex_integer_literal", "binary_integer_literal", "octal_integer_literal"}


def _declared(decl):
    owner = decl.parent
    return owner.parent if owner.type == "variable_declarator" else owner


def local(decl, value):
    target = _declared(decl)
    if _kind(decl) == "integral_type" and _field(target, "type").text == b"int":
        return value if type(value) is int else _UNKNOWN
    return _stored(_kind(decl), value)


class Steps:
    def _null_field(self, frame, target):
        """Only infer a null failure when the selected field is an instance field."""
        node = _field(target,"object")
        decl = frame.binding(node) if node.type=="identifier" else None
        if decl:
            file, where = frame.file, _declared(decl)
        else:
            _require(node in self.declarations, "unknown null receiver declaration")
            file, where = self.declarations[node]
        hint = _field(where,"type")
        _require(not where.child_by_field_name("dimensions") and hint.type=="type_identifier",
                 "unproved instance access")
        info = self.metadata(self.index.declared_type(self.index.owner(file, where),text(hint)))
        _require(_name(_field(target,"field")) in info.fields, "unproved instance access")
        raise Raised("NullPointerException",target)

    def member(self, frame, base, name, site, *, store=False):
        if base is _NULL and site.type == "field_access":
            self._null_field(frame,site)
        return super().member(frame,base,name,site,store=store)

    def expr(self, frame, node, depth=0):
        kind = node.type
        if kind not in _INTS and kind not in {"binary_expression","unary_expression"}:
            return super().expr(frame, node, depth)
        self.charge()
        _limit(depth<=24 and node.child_count<=64, "object expression limit exceeded")
        if kind in _INTS:
            return jint.literal(kind,node.text)
        op = _field(node,"operator").type
        if kind == "unary_expression":
            operand = _field(node,"operand")
            if op=="-" and operand.type=="decimal_integer_literal":
                return jint.unary(op, jint.literal(operand.type,operand.text,negative_operand=True))
            return jint.unary(op,self.expr(frame,operand,depth+1))
        left = self.expr(frame,_field(node,"left"),depth+1)
        if op in ("&&","||"):
            _require(type(left) is bool,"unproved Boolean operand")
            if left == (op=="||"):
                return left
        right = self.expr(frame,_field(node,"right"),depth+1)
        if op in ("&&","||"):
            _require(type(right) is bool,"unproved Boolean operand")
            return right
        if op in ("==","!=") and all(v is _NULL or isinstance(v,_REFS) for v in (left,right)):
            return (left==right)==(op=="==")
        if op=="+" and left is right is _TEXT:
            return _TEXT
        if op in ("/","%") and type(left) is type(right) is int and right==0:
            raise Raised("ArithmeticException",node)
        return jint.binary(op,left,right)

    def simple(self, frame, stmt):
        if stmt.type=="expression_statement":
            expr, = children(stmt)
            self.effect(frame,expr)
            return
        _require(stmt.type=="local_variable_declaration","expected local declaration")
        hint = _field(stmt,"type")
        _require(hint.type in ("type_identifier","scoped_type_identifier","boolean_type","integral_type")
                 and hint.text!=b"var","unsupported local type")
        declarations = stmt.children_by_field_name("declarator")
        _require(declarations,"missing local declaration")
        for syntax in declarations:
            self.charge()
            name = _field(syntax,"name")
            _require(frame.binding(name)==name and not syntax.child_by_field_name("dimensions"),
                     "missing local declaration identity")
            frame.values.pop(name,None)
            value = syntax.child_by_field_name("value")
            if value:
                frame.values[name] = local(name,self.expr(frame,value))

    def effect(self, frame, node):
        self.charge()
        if node.type in ("method_invocation","object_creation_expression"):
            self.expr(frame,node)
            return
        if node.type=="update_expression":
            seq = parts(node)
            _require(len(seq)==2,"unsupported counter form")
            name,op = seq if seq[0].type=="identifier" else reversed(seq)
            decl = frame.binding(name)
            _require(name.type=="identifier" and op.type in ("++","--") and decl
                     and type(frame.values.get(decl)) is int,"expected local int counter")
            frame.values[decl] = jint.binary("+" if op.type=="++" else "-",frame.values[decl],1)
            return
        _require(node.type=="assignment_expression","unsupported expression statement")
        target, rhs, op = (_field(node,key) for key in ("left","right","operator"))
        decl = frame.binding(target) if target.type=="identifier" else None
        if decl:
            if op.type=="=":
                value = self.expr(frame,rhs)
            else:
                _require(op.type in ("+=","-=","*=") and type(frame.values.get(decl)) is int,
                         "unsupported local update")
                value = jint.binary(op.type[0],frame.values[decl],self.expr(frame,rhs))
            frame.values[decl] = local(decl,value)
            return
        _require(op.type=="=","unsupported compound member store")
        if target.type=="identifier":
            receiver,name = frame.receiver,target
        else:
            _require(target.type=="field_access","unsupported store")
            receiver = self.expr(frame,_field(target,"object"))
            name = _field(target,"field")
        # Simple assignment evaluates the RHS before the null check at the store.
        value = self.expr(frame,rhs)
        values,key,kind = self.member(frame,receiver,name,target,store=True)
        values[key] = _stored(kind,value)
