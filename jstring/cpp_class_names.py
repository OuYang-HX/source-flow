"""Resolve simple class bindings in source order, including one-argument class templates."""
from collections import defaultdict

from . import destructor_dispatch as dt
from .arguments import _at
from .cpp_hierarchy import header
from .decision_errors import Exhausted, Unsupported
from .model import children
from .predicates import parts

_REASON = "unconfirmed C++ type binding"
_BOUND = 128
_EXTRA = ("only visible complete objects instantiate single-type templates, one argument per template",
          "simple file and named namespace scopes without external declarations or name injection")


def _need(test, reason=_REASON):
    if not test:
        raise Unsupported(reason)


def _items(root):
    for item in children(root):
        if item.type!="namespace_definition":
            yield b"", item
            continue
        seq = parts(item)
        _need(dt._kinds(seq)==["namespace","namespace_identifier","declaration_list"],
              "expected a single named namespace")
        name = dt._name(seq[1])
        for row in children(seq[-1]):
            yield name,row


def _template(item):
    seq = parts(item)
    _need(len(seq)==4 and seq[0].type=="template" and seq[1].type=="template_parameter_list"
          and seq[2].type in dt._RECORDS and seq[3].type==";")
    fields = parts(seq[1])
    _need(dt._kinds(fields)==["<","type_parameter_declaration",">"],"expected one type parameter")
    parameter = parts(fields[1])
    _need(dt._kinds(parameter) in (["typename","type_identifier"],["class","type_identifier"]))
    return seq[2],dt._name(parameter[1])


def bind(root,file):
    """Never use an unresolved local forward declaration to fall back to an outer type."""
    symbols, declarations, forwards = {},[],defaultdict(list)
    arguments, samples = {},defaultdict(list)
    generated = set()
    # Class references are integer indices in declaration order. Bindings that
    # name an instance additionally carry its underlying argument and location.
    def find(scope,word):
        key = (scope,word) if (scope,word) in symbols else (b"",word)
        _need(key in symbols and symbols[key] is not None,"missing or incomplete base declaration")
        return symbols[key]

    def actual(scope,node):
        _need(node.type=="type_descriptor" and len(parts(node))==1)
        value = parts(node)[0]
        if value.type=="primitive_type":
            _need(value.text in dt._FUNDAMENTAL and value.text!=b"void")
            return value.text
        _need(value.type=="type_identifier")
        index,argument,alias = find(scope,dt._name(value))
        _need(index not in generated and argument is None and alias is None)
        return index

    def type_use(scope,expr):
        if expr.type=="type_identifier":
            index,argument,alias = find(scope,dt._name(expr))
            _need(index not in generated or argument is not None,"template without a concrete argument")
            return index,argument,alias
        _need(expr.type=="template_type")
        seq = parts(expr)
        _need(dt._kinds(seq)==["type_identifier","template_argument_list"])
        index,outer,alias = find(scope,dt._name(seq[0]))
        _need(index in generated and outer is None and alias is None)
        args = parts(seq[1])
        _need(dt._kinds(args)==["<","type_descriptor",">"])
        value = actual(scope,args[1])
        _need(arguments.setdefault(index,value)==value,"multiple template arguments in scope")
        return index,value,None

    for count,(scope,item) in enumerate(_items(root),1):
        if count>_BOUND:
            raise Exhausted("class declaration binding limit exceeded")
        seq = parts(item)
        if item.type=="declaration":
            _need(len(seq)==3 and dt._kinds(seq[1:])==["identifier",";"])
            target,arg,alias = type_use(scope,seq[0])
            key = scope,dt._name(seq[1])
            _need(key not in symbols)
            symbols[key] = None
            if arg is not None:
                samples[target].append(dict(object=_at(file,item),alias=alias))
            continue
        if item.type=="alias_declaration":
            _need(dt._kinds(seq)==["using","type_identifier","=","type_descriptor",";"])
            key = scope,dt._name(seq[1])
            nested = parts(seq[3])
            _need(key not in symbols and len(nested)==1)
            target,arg,alias = type_use(scope,nested[0])
            _need(alias is None,"multiple levels of type aliases")
            symbols[key] = target,arg,_at(file,item)
            continue
        if item.type in dt._RECORDS and item.child_by_field_name("body") is None:
            _need(len(seq)==2 and seq[1].type=="type_identifier")
            key = scope,dt._name(seq[1])
            _need(key not in symbols,"repeated forward declaration")
            symbols[key] = None
            forwards[key].append(item)
            continue
        owner,param = _template(item) if item.type=="template_declaration" else (item,None)
        name,bases,final = header(owner)
        key = scope,name
        _need(key not in symbols or key in forwards and symbols[key] is None and param is None,
              "ambiguous class declaration")
        index = len(declarations)
        if param is not None:
            _need(param!=name)
            generated.add(index)
        parents,dependent = [],[]
        for base in bases:
            if base==param:
                dependent.append(len(parents))
                parents.append(None)
                continue
            ancestor,arg,alias = find(scope,base)
            _need(ancestor not in generated and arg is None, "dependent base alias")
            parents.append(ancestor)
        symbols[key] = index,None,None
        declarations.append((owner,name,parents,final,forwards.get(key,[]),dependent))
    _need(all(symbols[key] is not None for key in forwards),"forward declaration without definition")
    for index,(node,name,bases,final,prior,dependent) in enumerate(declarations):
        binding = {}
        if prior:
            binding["forward"] = _at(file,prior[0])
        if index in generated:
            _need(samples[index],"no complete object declaration for template")
            actual_type = arguments[index]
            _need(type(actual_type) is int and actual_type<index or type(actual_type) is bytes and not dependent,
                  "expected an earlier complete class for the base")
            for i in dependent:
                bases[i] = actual_type
            binding["instance"] = dict(argument=actual_type if type(actual_type) is int else None,
                                       dependent=dependent,uses=samples[index])
        _need(len(set(bases))==len(bases),"duplicate resolved base")
        yield node,name,bases,final,binding


def valid(row,index,path):
    from .review_inputs import _site
    from .review_queue import _clear
    def at(site):
        return _site(site) and site["file"]==path and site["byteOffset"]["end"]<=65536

    here = row["declaration"]["byteOffset"]
    if "forward" in row:
        return ("instance" not in row and at(row["forward"])
                and row["forward"]["byteOffset"]["end"]<=here["start"])
    if "instance" not in row:
        return True
    instance = row["instance"]
    if not _clear(instance) or "argument" not in instance:
        return False
    argument,links,uses = instance["argument"],instance.get("dependent"),instance.get("uses")
    if (argument is not None and (type(argument) is not int or not 0<=argument<index)
            or type(links) is not list or len(links)>1 or type(uses) is not list or not 1<=len(uses)<=_BOUND
            or any(type(j) is not int or not 0<=j<len(row["parents"])
                   or row["parents"][j]!=argument for j in links)):
        return False
    last = here["end"]
    for use in uses:
        if (not _clear(use) or not at(use.get("object")) or "alias" not in use
                or use["object"]["byteOffset"]["start"]<last):
            return False
        alias = use["alias"]
        if alias is not None and (not at(alias) or alias["byteOffset"]["start"]<here["end"]
                                  or alias["byteOffset"]["end"]>use["object"]["byteOffset"]["start"]):
            return False
        last = use["object"]["byteOffset"]["end"]
    return True
