"""Conjoin only the guards of the incoming tuple that supplied this word."""
from .argument_sources import _at
from .decision_errors import Exhausted
from .range_program import need
from .word_conditions import _MAX, combined, local_paths

LEGACY_NOTE = ("acyclic paths in each traversed caller and at the observation, immutable text parameters, "
               "ordinary total text tests and direct standalone calls, no implicit exceptions")
NOTE = ("acyclic paths in each traversed caller and at the observation, immutable text values, "
        "ordinary total text tests and direct standalone calls, no implicit exceptions")


class LinkedPaths:
    """Mixin for a snapshot query. Each recursive segment has its own scope."""
    def trace_linked(self,args,contract):
        self.contract = contract
        self.flags = "flags" in contract
        self.stages,self.tests,self.patterns = [],[],[]
        self.branch_programs = {}
        self.upstream,self.next_control = {},0
        roots,_ = self.trace_roots(args,True)
        return roots

    def visit(self,node,depth,frame=None):
        value = super().visit(node,depth,frame)
        if self.flags:
            from .word_flags import annotate
            annotate(self,node,frame,value[0])
        return value

    def check_bounds(self,roots=(0,)):
        return super().check_bounds((*roots,*(test["node"] for test in self.tests)))

    def expand_children(self,node,row,frame):
        if self.flags and self.branch is not None:
            from .word_flags import computed
            if computed(node,self.unit.lang):
                from .word_helper_choices import capture
                refs = capture(self,node,row,frame,condition=node,form="predicate")
                return "predicate-value",[(part,None) for part in refs],frame
        if frame is not None and self.branch is not None and node in self.branch.returns:
            from .word_helper_choices import capture
            test,yes,no,form = self.branch.returns[node]
            capture(self,node,row,frame,condition=test,form=form)
            return "alternatives",[(yes,None),(no,None)],frame
        if (frame is not None and self.branch is not None
                and node.type in ("conditional_expression","ternary_expression")):
            from .word_helper_choices import capture
            capture(self,node,row,frame)
            kind,refs = super().children(node,row)
            need(kind=="alternatives" and len(refs)==2,"expected two text operands")
            return kind,refs,frame
        return super().expand_children(node,row,frame)

    def children(self,node,row):
        kind,refs = super().children(node,row)
        if kind=="alternatives" and self.branch is not None:
            need(node in self.branch.inline,"missing conditional expression")
            self.branch.inline[node]["node"] = row["id"]
        return kind,refs

    def writes(self,node):
        refs = super().writes(node)
        if self.branch is not None and len(refs)>1:
            self.branch.record(self,node,refs)
        return refs

    def segment(self,file,unit,roots,argument,*,control=None):
        sink = not self.active
        call = control[0] if control else roots[0].parent.parent
        marker = file,unit.node,roots,call
        paths = local_paths(self,file,unit,self.contract)
        paths.slots = {}
        branch = self.branch = None
        if "joins" in self.contract:
            from .word_branches import Prefix
            branch = self.branch = Prefix(paths,call,roots)
            stage = branch.stage
        else:
            stage = paths.reach(call)
        # Include condition expressions in the *same* caller vector. Keep
        # their masks out of the value roots returned to the child frame.
        start = len(self.nodes)
        ids,masks = super().segment(file,unit,(*roots,*paths.slots),argument,
                                    control_site=call if control else None)
        n = len(roots)
        extra = {}
        tests = stage["tests"]
        for test in tests:
            test["node"] = ids[n+test["node"]]
        if branch:
            from .word_helper_choices import finish
            program = self.branch_programs.setdefault(marker,branch)
            finish(program,stage,paths)
            extra["flow"] = program.program
            if marker not in self.upstream:
                from .word_control_calls import trace
                formals = any(n["kind"] in ("parameter","incoming-parameter") for n in self.nodes[start:])
                self.upstream[marker] = [] if formals else trace(self,file,unit)
            if self.upstream[marker]:
                extra["controlParents"] = self.upstream[marker]
        if len(tests)+len(self.tests)>_MAX or len(self.stages)>=65:
            raise Exhausted("linked predicate or call limit exceeded")
        self.tests.extend(tests)
        self.patterns.extend(paths.patterns)
        # The caller assigns the invocation number immediately upon return.
        inv = control[1] if control else None if sink else self.invocations
        if getattr(self,"pair_names",None) is not None:
            self.pair_names.append(self.text_links.identity(unit.node))
        self.stages.append(dict(invocation=inv,call=_at(file,call),
                                owner=_at(file,unit.node),count=len(tests),gate=stage["gate"],**extra))
        return ids[:n],tuple(sorted({row[:n] for row in masks}))

    def linked_guards(self,options,lang):
        proof = dict(routes=self.stages,tests=self.tests,
                     parameters=list(dict.fromkeys(t["node"] for t in self.tests)))
        return combined(options,proof,self.patterns,lang)


class Routes:
    """Verify stage ownership and project the tests for each chosen call chain."""
    def __init__(self,nodes,proof):
        from .review_inputs import _member,_site
        from .range_links import path
        need(proof.keys()=={"tests","parameters","routes"},"expected a linked condition table")
        self.tests,self.stages = proof["tests"],proof["routes"]
        need(type(self.tests) is list and len(self.tests)<=_MAX and type(self.stages) is list
             and 1<=len(self.stages)<=65,"invalid linked test count")
        calls = {}
        for row in nodes:
            if row["kind"]=="incoming-parameter":
                for edge in row["edges"]:
                    key = edge["invocation"]
                    need(type(key) is int and calls.setdefault(key,edge["call"])==edge["call"])
        first = 0
        self.groups,self.choices,self.activations,self.lookups = {},{},{},{}
        self.joined = "flow" in self.stages[0]
        from .word_control_calls import verify as verify_control
        self.parents,self.control_count = verify_control(self.stages,calls,self.joined)
        fields = {"call","owner","invocation","gate","count"}
        if self.joined:
            fields.add("flow")
        steps = 0
        for i,stage in enumerate(self.stages):
            need(type(stage) is dict and stage.keys() in (fields,fields|{"controlParents"}))
            call,owner,inv = stage["call"],stage["owner"],stage["invocation"]
            need(_site(owner) and _member(owner,call) and path(owner["file"])==owner["file"])
            if inv is None:
                need(_member(call,nodes[0]["site"]),"unbound observation guard")
            gate,n = stage["gate"],stage["count"]
            need(type(n) is int and 0<=n<=_MAX and first+n<=len(self.tests)
                 and type(gate) is str and len(gate)==1<<n and "1" in gate and set(gate)<={"0","1"})
            self.groups[inv] = first,n,gate
            helpers = {}
            if self.joined:
                from .word_branches import verify
                steps += len(stage["flow"]["steps"])
                if steps>1024:
                    raise Exhausted("linked text prefix limit exceeded")
                self.choices[inv],self.activations[inv],helpers = verify(stage,nodes,self.tests[first:first+n])
                from .word_lookups import groups
                self.lookups[inv] = groups(self.tests[first:first+n],self.activations[inv],helpers)
            for j,test in enumerate(self.tests[first:first+n]):
                k,p = test["node"],test["site"]
                need(type(k) is int and 0<=k<len(nodes),"unbound condition root")
                if "pattern" in test:
                    from .word_patterns import verify as pattern
                    need(self.joined,"expected a local pattern within a verified prefix")
                    scope = nodes[helpers[j]]["target"] if j in helpers else owner
                    pattern(test,scope,nodes[k]["site"])
                if j in helpers:
                    source = nodes[k]
                    left,right = source["site"]["byteOffset"],p["byteOffset"]
                    need(_site(source["site"]) and _site(p) and p["file"]==source["site"]["file"]
                         and source.get("frame")==helpers[j]
                         and (source["kind"] in ("read","plus","call-return","return-argument","alternatives","text-compose")
                              or test["op"]=="flag" and source["kind"]=="literal")
                         and right["start"]<=left["start"] and left["end"]<=right["end"]
                         and (left!=right or test["op"]=="flag"),
                         "misplaced helper condition")
                    continue
                need(_member(owner,p) and _member(owner,nodes[k]["site"])
                     and (p["byteOffset"]["end"]<=call["byteOffset"]["start"]
                          or self.joined and _member(call,p)),"misplaced caller predicate")
                source = nodes[k]
                left,right = source["site"]["byteOffset"],p["byteOffset"]
                if source["kind"] in ("parameter","incoming-parameter"):
                    need(left["end"]<=right["start"],"misplaced condition parameter")
                else:
                    need((source["kind"] in ("read","plus","call-return","text-compose") or self.joined and source["kind"]=="alternatives"
                          or test["op"]=="flag" and source["kind"]=="literal") and "frame" not in source
                         and right["start"]<=left["start"] and left["end"]<=right["end"]
                         and (left!=right or test["op"]=="flag"),
                         "condition operand outside its predicate")
            first += n
        need(first==len(self.tests),"unbound predicate")
        # State offsets of all predicates are fixed for the whole snapshot.
        self.layout = dict(tests=self.tests,parameters=proof["parameters"],gate="1"*(1<<first))
        self.used = set()
        if self.joined:
            needed = {i for i,node in enumerate(nodes) if node["kind"] in ("alternatives","predicate-value")
                      or node["kind"]=="read" and len(node["edges"])>1}
            need(needed==set().union(*self.choices.values()),"missing or unmatched joined reads")

    def select(self,model,reached,visit,binding):
        # A guard-only formal can itself require an incoming tuple. Consume
        # the closure before committing masks or counts for this binding.
        todo = {None,*reached}
        selected = set()
        while todo:
            for inv in todo:
                selected.add(inv)
                if inv in self.parents:
                    from .invocation_vectors import incoming
                    reached.add(incoming(self.parents[inv],binding)["invocation"])
                offset,count,_ = self.groups[inv]
                for index in range(offset,offset+count):
                    visit(self.tests[index]["node"])
            todo = reached-selected
        self.used.update(selected)
        model.selected = selected
        active,gate = [],"1"
        model.flag_tests = set()
        model.lookups = []
        model.joined_reads,model.predicates,model.test_reach = {},{},[]
        for inv,(offset,count,local) in self.groups.items():
            if inv in selected and self.joined:
                model.test_reach.extend((len(active),bits,len(local)-1) for bits in self.activations[inv])
                model.lookups.extend((i+len(active),mask<<len(active)) for i,mask in self.lookups[inv])
                for key,table in self.choices[inv].items():
                    need(key not in model.joined_reads and key not in model.predicates,
                         "overlapping text choice frames")
                    if model.nodes[key]["kind"]=="predicate-value":
                        model.predicates[key] = len(active),table
                    else:
                        model.joined_reads[key] = len(active),table
            if inv in selected and count:
                model.flag_tests.update(len(active)+j for j,t in enumerate(self.tests[offset:offset+count])
                                        if t["op"]=="flag")
                active.extend(model.all_guards[offset:offset+count])
                gate = "".join(gate if bit=="1" else "0"*len(gate) for bit in local)
        model.spend(len(gate)+len(selected))
        model.guards,model.gate = active,gate
        model.guard_parameters = list(dict.fromkeys(k for k,_,_ in active))

    def complete(self):
        need(self.used==self.groups.keys(),"unused caller predicate group")
