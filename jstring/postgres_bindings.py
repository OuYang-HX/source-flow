"""Opt-in PostgreSQL projection bindings, with explicit merged-column origins."""
from tree_sitter import Node

from .arguments import _at
from .sql_columns import _key
from .sql_lineage import (_CASTS, _CLOCK, _LIMIT, _SCOPE, _lookup, _relations,
                          describe as lineage)
from .sql_projection import _WORD, _budget, _kinds, _name, _need, _parts
from .sql_segments import Segments


class Bindings(Segments):
    casts = _CASTS | {"keyword_date","keyword_boolean","keyword_interval",
                      "keyword_json","keyword_jsonb","keyword_uuid","double"}
    delimited = True

    def __init__(self,file,*,track_rows):
        super().__init__(file,track_rows=track_rows)
        self.combined = {}
        self.joins = []

    @staticmethod
    def column_key(node):
        if node.type in {"identifier","literal"} and node.text.startswith(b'"'):
            return _name(node)
        # PostgreSQL permits a keyword as an output label after an
        # explicit AS. Do not relax expression or relation resolution.
        parent = node.parent
        if (node.type=="identifier" and parent and parent.type=="term"
                and parent.child_by_field_name("alias")==node
                and _kinds(_parts(parent))[-2:]==("keyword_as","identifier") and _WORD.fullmatch(node.text)):
            return node.text.lower()
        return _key(node)

    def term(self,term,scope):
        value,frame,label = super().term(term,scope)
        if value.type=="literal" and value.text.startswith(b'"') and label==term:
            label = value
        if value.type=="all_fields" and id(scope) in self.combined:
            _need(len(_parts(value))>1,"merged headings need explicit projections")
        return value,frame,label

    def relations(self,node,scope):
        using = []
        yield from _relations(node,using)
        if not using:
            return
        _need(len(scope)==2 and len(using)==1, "expected one binary USING join")
        names = using[0]
        _budget(len(names)<=32,_LIMIT)
        keys = {self.column_key(n) for n in names}
        _need(keys and len(keys)==len(names),"duplicate merged column")
        for source in scope.values():
            _need(isinstance(source,Node) or isinstance(source,dict) and keys<=source.keys(),
                  "unconfirmed USING column")
        # Retain the source frame. A later nested frame must never reuse its id.
        self.combined[id(scope)] = scope,keys
        self.joins.append(dict(site=_at(self.file,node),keys=[_at(self.file,n) for n in names]))

    def field(self,node,scope,depth):
        parts = (node,) if node.type=="literal" else _parts(node)
        if len(parts)==1 and parts[0].type=="identifier" and parts[0].text.lower() in _CLOCK:
            return {}
        leaf = parts[-1]
        key = self.column_key(leaf)
        if len(parts)==1:
            merged = self.combined.get(id(scope))
            if merged and key in merged[1]:
                refs = {}
                for source in scope.values():
                    origins = self.column(source,key,leaf,depth)
                    self.merged += len(origins)
                    _budget(self.merged<=2048,_LIMIT)
                    refs.update(origins)
                return refs
            source = self.bare_source(scope,key)
        else:
            _need(_kinds(parts)==("object_reference",".","identifier"),_SCOPE)
            source = _lookup(scope,parts[0])
        return self.column(source,key,leaf,depth)

    def answer(self,node,statement):
        result = super().answer(node,statement)
        result.update(sources="bindings",dialect="postgresql",mergedColumns=self.joins)
        result["assumptions"].extend([
            "double-quoted column identifiers are case sensitive, ordinary relation names only",
            "unqualified USING columns depend structurally on both bindings, even in outer joins",
        ])
        return result


def describe(flow,file,node,unit,*,contract):
    return lineage(flow,file,node,unit,query=Bindings)
