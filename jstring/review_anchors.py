"""Pair a single changed data leaf in an otherwise identical call.

Lock only unique, byte-identical mapped calls. Include all other records
when checking for competing candidates. A new pair is navigation only. It is never evidence for deferral.
"""
from collections import Counter

from .structure import FUNCTIONS

_MAX_SITES = 2048
_MAX_BYTES = 8*1024*1024
_MAX_NODES = 65536
_MAX_CALL = 2048
_MAX_LEAVES = 16
_MAX_HEADER = 1024
_MANY = object()
_ATOMS = {"identifier","literal","number","number_literal","decimal_integer_literal","integer",
          "integer_literal","float","float_literal","string","string_literal","interpreted_string_literal",
          "true","false","boolean_literal","character_literal"}
_EXPR = {"binary_expression","binary_operator","parenthesized_expression","unary_expression",
         "unary_operator","term","field"}


class _Limit(Exception):
    pass


def _scope(call,source,lang):
    for _ in range(48):
        call = call.parent
        if call is None or call.has_error:
            return None
        if call.type in FUNCTIONS:
            body = call.child_by_field_name("body")
            if body is None or call.child_count>128:
                return None
            # The first executable statement can follow a new comment
            # inside a Python block. Stop at the declaration itself.
            end = call.start_byte
            for part in call.children:
                if part==body:
                    break
                if not part.is_extra:
                    end = part.end_byte
            if not 0<end-call.start_byte<=_MAX_HEADER:
                return None
            return call.type,source[call.start_byte:end]
        if lang=="sql" and call.type=="statement":
            # Only a top-level projection. The source relation and any
            # other clauses must be identical as well.
            if not call.parent or call.parent.type!="program" or not 1<=call.named_child_count<=2:
                return None
            select = call.named_child(0)
            if select.type!="select" or call.end_byte-select.end_byte>_MAX_HEADER:
                return None
            return call.type,source[select.end_byte:call.end_byte]
    return None


def _atoms(call):
    if call.type=="invocation":
        roots = call.children_by_field_name("parameter")
    elif call.type in ("call","call_expression","method_invocation"):
        args = call.child_by_field_name("arguments")
        if not args:
            return ()
        roots = args.named_children
    else:
        return ()
    pending,result = list(roots),[]
    while pending:
        node = pending.pop()
        if node.is_extra or node.has_error:
            return ()
        if node.type in _ATOMS:
            if node.type=="string" and any(c.type=="interpolation" for c in node.named_children):
                return ()
            result.append(node)
            if len(result)>_MAX_LEAVES:
                return ()
        elif node.type in _EXPR:
            pending.extend(node.named_children)
        else:
            return ()
    # The callee by itself is not a distinguishing argument.
    return result if len(result)>1 else ()


class _Index:
    def __init__(self,edits):
        self.edits = edits
        self.whole = {}
        self.nodes,self.remaining = _MAX_NODES,_MAX_BYTES
        self.by_site = {}
        self.tables = [{},{}]

    def insert(self,side,ev,site,source):
        lo,hi = site.match
        a,b = site.span
        if (not site.line or site.digest is None or not site.language or hi-lo>_MAX_CALL
                or site.language!="sql" and not site.names):
            return
        call = ev.exact_node(site.file,lo,hi)
        chosen = call if site.span==site.match else ev.exact_node(site.file,a,b)
        if (not call or not chosen or call.is_extra or chosen.is_extra or not chosen.is_named
                or call.has_error or call.descendant_count>128):
            return
        self.nodes -= call.descendant_count
        if self.nodes<0:
            raise _Limit
        scope = _scope(call,source,site.language)
        if not scope:
            return
        leaves = _atoms(call)
        self.remaining -= (len(scope[1])+hi-lo)*(1+len(leaves))
        if self.remaining<0:
            raise _Limit
        shape = (site.key(),site.names,site.language,scope,call.type,chosen.type,a-lo,hi-b)
        self.whole[site] = shape,source[lo:hi]
        for leaf in leaves:
            if self.edits!="any" and (self.edits=="identifier")!=(leaf.type=="identifier"):
                continue
            start,end = leaf.byte_range
            if not a<=start<end<=b:
                continue
            parent = leaf.parent
            # Delimit the hole by exact bytes, never by approximate text
            # distance or a preferred line number.
            key = shape,leaf.type,parent.type,source[lo:start],source[end:hi]
            self.by_site.setdefault(site,[]).append((key,source[start:end]))

    def build(self,pairs):
        # A unique unchanged call already consumed by the byte mapper
        # cannot also be a competing edit. Duplicates are never locked.
        occurrences = Counter(self.whole.values())
        for a,b,method in pairs:
            if (method=="mapped" and a in self.whole and self.whole[a]==self.whole.get(b)
                    and occurrences[self.whole[a]]==2):
                continue
            for side,site in enumerate((a,b)):
                table = self.tables[side]
                for key,_ in self.by_site.get(site,()):
                    table[key] = _MANY if key in table else site

    def partner(self,site,side):
        found = None
        for key,old in self.by_site.get(site,()):
            other = self.tables[1-side].get(key)
            if other is None:
                continue
            if other is _MANY or found is not None or self.tables[side][key] is _MANY:
                return None
            # An equivalent unchanged record competes too. It can never be
            # used to justify a link between two other, edited records.
            if any(k==key and value==old for k,value in self.by_site[other]):
                return None
            found = other
        return found


def supplement(pairs,before,after,base,head,edits):
    edits = "any" if edits is True else edits
    pairs = list(pairs)
    if not any(method=="unpaired" for _,_,method in pairs):
        return pairs,dict(edits=edits,paired=0,limited=False)
    index = _Index(edits)
    old = set()
    try:
        if sum(int(a is not None)+int(b is not None) for a,b,_ in pairs)>_MAX_SITES:
            raise _Limit
        for a,b,method in pairs:
            if a is not None:
                index.insert(0,base,a,before[a.file])
                if method=="unpaired":
                    old.add(a)
            if b is not None:
                index.insert(1,head,b,after[b.file])
    except _Limit:
        # A partial index cannot establish uniqueness.
        return pairs,dict(edits=edits,paired=0,limited=True)
    index.build(pairs)
    used = set()
    for i,(_,b,method) in enumerate(pairs):
        if b is None or method!="unpaired":
            continue
        a = index.partner(b,1)
        if a in old and a not in used and index.partner(a,0) is b:
            pairs[i] = a,b,"anchor"
            used.add(a)
    return [p for p in pairs if p[1] is not None or p[0] not in used],dict(edits=edits,paired=len(used),limited=False)
