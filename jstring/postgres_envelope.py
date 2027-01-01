"""Private, byte-preserving view of one parenthesized PostgreSQL query body."""
from collections import OrderedDict

from tree_sitter import Parser

from . import languages
from .decision_errors import Exhausted, is_strict
from .postgres_bindings import Bindings
from .sql_fragments import _lex
from .sql_projection import _Budget, _Unknown, _budget, _kinds, _need, _parts, _tokens

_LIMIT = "SQL query envelope limit exceeded"


def _envelope(data):
    _budget(len(data)<=32768,_LIMIT)
    _need(b"\0" not in data)
    tokens = []
    stack,mates = [],{}
    for a,b,word in _lex(data):
        _budget(len(tokens)<4096,_LIMIT)
        if word==b"(":
            _budget(len(stack)<48,_LIMIT)
            stack.append(len(tokens))
        elif word==b")":
            _need(stack)
            mates[stack.pop()] = len(tokens)
        tokens.append((a,b,word))
    if tokens and tokens[-1][2]==b";":
        tokens.pop()
    words = [w for _,_,w in tokens]
    _need(not stack and len(tokens)>=7 and b";" not in words)
    header = tuple(words[:2])
    _need(header in { (b"insert",b"into"),(b"create",b"table") })
    i = 5 if words[3]==b"." else 3
    if header[0]==b"create":
        _need(words[i]==b"as")
        i += 1
    elif words[i]==b"(" and mates.get(i)!=len(tokens)-1:
        # An INSERT column list must remain intact. The parsed list is
        # independently checked by the ordinary column binder.
        _need(i in mates)
        i = mates[i]+1
    _need(i+2<len(tokens) and mates.get(i)==len(tokens)-1 and words[i+1] in (b"with",b"select"))
    left,right = tokens[i][0],tokens[-1][0]
    parse = bytearray(data)
    parse[left] = parse[right] = 32
    parsed = bytes(parse)
    root = Parser(languages.grammar("sql")).parse(parsed).root_node
    _need(not root.has_error and _kinds(_parts(root)) in (("statement",),("statement",";")))
    _budget(root.descendant_count<=4096,_LIMIT)
    _tokens(root,parsed,cast_aliases=True)
    statement = _parts(root)[0]
    parts = _parts(statement)
    _need(len(parts)==1 and parts[0].type==("insert" if header[0]==b"insert" else "create_table"))
    terms = _parts(parts[0])
    if header[0]==b"insert":
        _need(len(terms)>=4)
        terms = terms[4:] if terms[3].type=="list" else terms[3:]
    else:
        _need(terms and terms[-1].type=="create_query")
        terms = _parts(terms[-1])
    _need(terms and terms[0].start_byte==tokens[i+1][0] and terms[-1].end_byte==tokens[-2][1])
    return statement,(tokens[0][0],tokens[-1][1]),left,right


def assess(view,file,start,end):
    """Use the same bounded fragment store as sql_projection, never the default AST."""
    data = view.evaluator._sql_fragments[file]
    if type(start) is not int or type(end) is not int or not 0<=start<end<=len(data):
        return None
    cache = getattr(view,"_query_envelopes",None)
    if cache is None:
        cache = view._query_envelopes = OrderedDict()
    try:
        if file not in cache:
            try:
                cache[file] = _envelope(data)
            except _Budget:
                raise
            except _Unknown:
                cache[file] = None
            if len(cache)>4:
                cache.popitem(last=False)
        cache.move_to_end(file)
        if cache[file] is None:
            return None
        statement,span,left,right = cache[file]
        _need((start,end) in (span,(0,len(data))))
        answer = Bindings(file,track_rows=b"*" in data).answer(statement,statement)
        site = dict(file=file,line=data.count(b"\n",0,start)+1,byteOffset=dict(start=start,end=end))
        answer.update(site=site,queryParentheses=[left,right])
        answer["assumptions"].append("one parenthesized query body, original byte coordinates")
        return dict(site,language="sql",facts={"sql_output_segments":answer})
    except (_Budget,RecursionError) as exc:
        if is_strict():
            raise Exhausted(_LIMIT) from exc
    except _Unknown:
        pass
    return None
