"""Lower selected native return declarations to a bounded, name-free instruction graph."""
from collections import OrderedDict

from .arguments import _at
from .direct_calls import _c_function, Unresolved
from .decision_errors import Exhausted, Unsupported
from .model import children
from .native_text_plan import _identifier
from .predicates import parts

FUNCTIONS, OBJECTS, OPERATIONS, ROWS, STEPS = 12, 64, 256, 256, 32768
BINARY = ("+","-","*","==","!=","<","<=",">",">=")
_LIMIT = "return region budget exceeded"


def need(ok, message="unsupported return declaration"):
    if not ok:
        raise Unsupported(message)


def limit(ok):
    if not ok:
        raise Exhausted(_LIMIT)


def _name(node):
    need(node and node.type=="identifier","expected a simple local name")
    return _identifier(node).text


def _integer(node):
    raw = node.text
    need(node.type=="number_literal" and raw.isdigit() and (len(raw)==1 or not raw.startswith(b"0"))
         and len(raw)<=5 and int(raw)<=32767,"expected a small decimal integer")
    return int(raw)


def _pointer(node):
    seq = parts(node)
    need(node.type=="pointer_declarator" and len(seq)==2 and seq[0].type=="*")
    return seq[1]


def _signature(fn):
    head = parts(fn)
    if head and head[0].type=="storage_class_specifier" and head[0].text==b"static":
        head = head[1:]
    need(len(head)==3 and head[0].text==b"int" and head[2].type=="compound_statement")
    decl = _pointer(head[1])
    sig = parts(decl)
    need(decl.type=="function_declarator" and len(sig)==2 and sig[1].type=="parameter_list")
    return _name(sig[0]),children(sig[1]),children(head[2])


def _local(node):
    seq = parts(node)
    static = bool(seq and seq[0].type=="storage_class_specifier" and seq[0].text==b"static")
    if static:
        seq = seq[1:]
    need(len(seq)==3 and seq[0].text==b"int" and seq[-1].type==";","expected a single int declaration")
    decl,init = seq[1],None
    if decl.type=="init_declarator":
        fields = parts(decl)
        need(len(fields)==3 and fields[1].type=="=")
        decl,init = fields[0],fields[-1]
    if decl.type=="pointer_declarator":
        need(init and not static,"expected an initialized pointer alias")
        return _name(_pointer(decl)),"pointer",False,0,init
    if decl.type=="array_declarator":
        shape = parts(decl)
        need(len(shape)==4 and shape[1].type=="[" and shape[-1].type=="]" and not init)
        size = _integer(shape[2])
        need(size>0,"empty array")
        return _name(shape[0]),"array",static,size,None
    return _name(decl),"int",static,1,init


def _index(root):
    limit(root.end_byte<=65536 and root.descendant_count<=8192)
    need(not any(x in root.text for x in (b"#",b"%:",b"??",b"\\",b"\0")),"unsupported preprocessing")
    functions,objects = {},{}
    for item in children(root):
        if item.type=="function_definition":
            try:
                name = _name(_c_function(item))
            except Unresolved as exc:
                raise Unsupported("ambiguous native function declaration") from exc
            need(name not in functions and name not in objects,"ambiguous function")
            functions[name] = item
        else:
            need(item.type=="declaration")
            name,kind,_,size,init = _local(item)
            need(name not in objects and name not in functions and kind!="pointer")
            if init is not None:
                _integer(init)
            objects[name] = item,kind,size
            limit(len(objects)<=OBJECTS)
    return functions,objects


def prepare(view,file,selected):
    """Share the name index and lower only the selected routine and reachable helpers."""
    root = view.evaluator.root_of(file)
    need(root and selected.type=="return_statement" and selected.parent
         and selected.parent.type=="compound_statement","expected a whole return statement")
    cache = getattr(view,"_region_headers",None)
    if cache is None:
        view._region_headers = cache = OrderedDict()
    if file not in cache:
        if len(cache)>=16:
            cache.popitem(last=False)
        cache[file] = _index(root)
    cache.move_to_end(file)
    functions,definitions = cache[file]
    globals_,regions,programs,known = {},[],[],{}
    total = 0

    def region(node,index,static,size):
        limit(len(regions)<OBJECTS)
        regions.append(dict(site=_at(file,node),owner=index,storage="static" if static else "automatic",extent=size))
        return len(regions)-1

    for word,(source,kind,size) in definitions.items():
        globals_[word] = source,kind,region(source,-1,True,size)
    target = selected.parent.parent
    need(target and target.parent==root and target.type=="function_definition","expected a file-level routine")

    def compile_body(name):
        nonlocal total
        if name in known:
            return known[name]
        fn = functions[name]
        _,params,body = _signature(fn)
        limit(len(programs)<FUNCTIONS and len(params)<=6 and len(body)<=65)
        need(body and body[-1].type=="return_statement" and all(n.type=="declaration" for n in body[:-1]),
             "expected immutable initializers and one return")
        ret = body[-1]
        index = known[name] = len(programs)
        types,ops,steps,values,objects = [],[],[],{},{}
        programs.append(dict(declaration=_at(file,fn),site=_at(file,ret),parameters=types,
                             instructions=ops,initializers=steps))

        def emit(*instruction):
            nonlocal total
            total += 1
            limit(total<=OPERATIONS)
            ops.append(list(instruction))
            return len(ops)-1

        def obj(word):
            need(word in objects,"unresolved object")
            return emit("base",objects[word])

        def input_value(word):
            need(word in values,"missing or uninitialized binding")
            return values[word]

        for word,(source,kind,number) in globals_.items():
            if source.end_byte<=fn.start_byte:
                objects[word] = number
                if kind=="array":
                    values[word] = obj(word)

        if len(params)==1 and [a.text for a in parts(params[0])]==[b"void"]:
            params = []
        for i,param in enumerate(params):
            seq = parts(param)
            need(param.type=="parameter_declaration" and len(seq)==2 and seq[0].text in (b"int",b"bool"))
            ptr = seq[1].type=="pointer_declarator"
            word = _name(_pointer(seq[1]) if ptr else seq[1])
            need(word not in values and word not in objects and word not in functions)
            need(not ptr or seq[0].text==b"int")
            types.append("pointer" if ptr else seq[0].text.decode())
            values[word] = emit("input",i)
            if not ptr and seq[0].text==b"int":
                objects[word] = region(param,index,False,1)

        def expr(node,depth=0):
            limit(depth<48)
            def child(n):
                return expr(n,depth+1)
            kind = node.type
            if kind=="identifier":
                return input_value(_name(node))
            if kind=="number_literal":
                return emit("int",_integer(node))
            seq = parts(node)
            if kind=="parenthesized_expression" and len(seq)==3:
                return child(seq[1])
            if kind=="unary_expression" and len(seq)==2 and seq[0].type in ("-","+","!"):
                return emit("unary"+seq[0].type,child(seq[1]))
            if kind=="binary_expression" and len(seq)==3 and seq[1].type in BINARY:
                return emit(seq[1].type,child(seq[0]),child(seq[2]))
            if kind=="conditional_expression" and len(seq)==5:
                return emit("choose",child(seq[0]),child(seq[2]),child(seq[4]))
            if kind=="pointer_expression" and len(seq)==2 and seq[0].type=="&":
                arg = seq[1]
                while arg.type=="parenthesized_expression" and len(parts(arg))==3:
                    arg = parts(arg)[1]
                if arg.type=="identifier":
                    word = _name(arg)
                    need(word not in values or ops[values[word]][0]!="base","address of entire array")
                    return obj(word)
                sub = parts(arg)
                if arg.type=="pointer_expression" and len(sub)==2 and sub[0].type=="*":
                    return emit("element",child(sub[1]))
                if arg.type=="subscript_expression":
                    if len(sub)==4:
                        at = sub[2]
                    else:
                        need(len(sub)==2 and sub[1].type=="subscript_argument_list" and len(parts(sub[1]))==3)
                        at = parts(sub[1])[1]
                    return emit("element",emit("+",child(sub[0]),child(at)))
            if kind=="call_expression" and len(seq)==2 and seq[1].type=="argument_list":
                callee = _name(seq[0])
                need(callee in functions and functions[callee].end_byte<=fn.start_byte,
                     "expected an earlier direct nonrecursive helper")
                target = compile_body(callee)
                return emit("call",target,*(child(a) for a in children(seq[1])))
            raise Unsupported("unsupported return expression")

        for declaration in body[:-1]:
            word,kind,static,extent,init = _local(declaration)
            need(word not in values and word not in objects and word not in functions,"duplicate local")
            if kind!="pointer":
                objects[word] = region(declaration,index,static,extent)
            if kind=="array":
                values[word] = obj(word)
            elif init is not None:
                if static:
                    _integer(init)
                # The address of a static scalar is known, its stored value is not.
                else:
                    value = expr(init)
                    values[word] = value
                    steps.append([value,kind])
        result = parts(ret)
        need(len(result)==3 and result[0].type=="return" and result[2].type==";")
        programs[index]["result"] = expr(result[1])
        return index

    compile_body(_name(_c_function(target)))
    need(programs[0]["site"]==_at(file,selected),"selection is not the final return")
    return programs,regions
