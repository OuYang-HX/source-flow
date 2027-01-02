"""Count distinct input words up to two, without retaining their spelling."""
from collections import Counter
from itertools import product
from math import prod

from .decision_errors import Unsupported
from .invocation_vectors import vectors
from .word_effects import _CLASSES, _ROWS, _Effects, _limit, _need
from .word_projection import group_tests

NOTE = ("exact text of concatenated words at two admitted inputs, "
        "other entry slots fixed, no normalization or implicit conversion")


class _Text(_Effects):
    def __init__(self,nodes,proof,guards,entry):
        _need(type(proof) is dict and proof.get("accepting")=="0" and entry is not None)
        proof = proof.copy()
        self.weights = proof.pop("symbols",None)
        self.joint = "joint" in proof
        self.flags = entry.get("flags")=="booleans"
        self.boolean_mask = 0
        self.binding_roles = {}
        joint = proof.pop("joint",None)
        super().__init__(nodes,proof,guards=guards,entry=entry)
        _need(type(self.weights) is list and len(self.weights)==len(self.generators)
              and all(type(v) is int and 1<=v<=2 for v in self.weights))
        if self.joint:
            from .joint_words import literal_words
            _need(guards is not None)
            self.spellings = {}
            self.literal_words = literal_words(self,joint)

    def classes_for(self,tests):
        """Walk one path per word, expanding at most two arrivals per state.

        Two different prefixes reaching a state accept exactly the same
        suffixes. Extending them by a common suffix keeps the words distinct.
        """
        if tests in self.partitions:
            return self.partitions[tests]
        full = tests is None
        initial = tuple(range(self.width)) if full else tuple(start for _,start,_ in tests)
        queue,hits,counts = [initial],Counter({initial:1}),Counter()
        if self.joint:
            trail,first = [None],{}
        for index,row in enumerate(queue):
            self.spend((len(row)+1)*len(self.generators))
            if full:
                key = tuple(1<<i for i in row)
            else:
                key = sum(1<<bit for k,(bit,_,yes) in enumerate(tests) if row[k]==yes)
            counts[key] = min(2,counts[key]+1)
            if self.joint:
                first.setdefault(key,index)
            for token,(gen,n) in enumerate(zip(self.generators,self.weights,strict=True)):
                after = tuple(gen[i] for i in row)
                copies = min(n,2-hits[after])
                if copies:
                    hits[after] += copies
                    _limit(len(hits)<=_CLASSES)
                    queue.extend([after]*copies)
                    if self.joint:
                        trail.extend([(index,token)]*copies)
        if self.joint:
            from .joint_words import unique
            self.spellings[tests] = unique(self,trail,first,counts)
        if full:
            self.max_maps = len(hits)
        else:
            self.projected += len(hits)
        result = tuple(counts.items())
        self.partitions[tests] = result
        return result

    def cardinality(self,code,roots,*,vary=None):
        # In a concatenation of fixed pieces and copies, changing just
        # one participating word always changes the output. Different
        # lengths change the total length. Equal lengths differ at the
        # first copy of the changed word.
        keys = [k for k in code if k in self.inputs.positions]
        # A selected input used only by a guard may vary between visits.
        # It contributes neither an output copy nor a fixed-word constraint.
        mask = self.inputs.mask if vary is None else vary
        moving = [i for i,k in enumerate(keys) if self.inputs.positions[k] & mask
                  and (self.data_keys is None or k in self.data_keys)]
        fixed = [i for i,k in enumerate(keys) if not self.inputs.positions[k] & mask]
        if not self.guards:
            if vary is None:
                self.count += 1
                self.feasible += 1
            return (2 if moving else 1),int(bool(moving))
        mapped = group_tests(self,code,keys)
        if mapped is None:
            partitions = [None]*len(keys)
        else:
            tests,known = mapped
            partitions = [tuple(tests[k]) for k in keys]
        columns = [self.classes_for(p) for p in partitions]
        if self.joint:
            spellings = [self.spellings[p] for p in partitions]
        size = prod(map(len,columns))
        if vary is None:
            _limit(self.count+size<=_ROWS)
            self.count += size
        self.spend(size*(len(keys)+1))
        by_fixed = {}
        uncertain = False
        for variant in product(*columns):
            if mapped is None:
                values = {k:effect for k,(effect,_) in zip(keys,variant,strict=True)}
                self.spend(len(code))
                self.compose(values,code,self.width)
                if not self.allowed(values):
                    continue
            else:
                row = known
                for mask,_ in variant:
                    row |= mask
                if self.gate[row]!="1":
                    continue
            if vary is None:
                self.feasible += 1
            stable = tuple(variant[i][0] for i in fixed)
            many = any(variant[i][1]>=2 for i in moving)
            if stable in by_fixed:
                prior,count = by_fixed[stable]
                differences = sum(prior[i][0]!=variant[i][0] for i in moving)
                many |= count==2 or differences==1
                if differences>1 and not many:
                    different = None
                    if self.joint:
                        from .joint_words import compare
                        different = compare(self,code,roots,keys,spellings,prior,variant)
                    many = different is True
                    uncertain |= different is None
            by_fixed[stable] = variant,2 if many else 1
        maximum = max((n for _,n in by_fixed.values()),default=0)
        if maximum<2 and uncertain:
            raise Unsupported("coupled singleton text choices need joint word equality")
        return maximum,len(by_fixed) if moving else 0


def solve(nodes,roots,proof,*,guards,entry):
    model = _Text(nodes,proof,guards,entry)
    counts,fixed,repeats = [],[],[]
    masks = []
    for code,repeated in vectors(model,roots,"word identity"):
        if model.routes and model.routes.joined:
            from .choice_words import solve as choices
            _need(entry.get("inputs")=="open")
            number,groups,changing = choices(model,code,roots)
            masks.append(changing)
        else:
            number,groups = model.cardinality(code,roots)
            if entry.get("inputs")=="open":
                from .open_words import independent
                masks.append(independent(model,code,roots,number))
        counts.append(number)
        fixed.append(groups)
        repeats.append(len(repeated))
    if not model.feasible:
        raise Unsupported("no caller tuple reaches the text observation")
    if model.routes:
        model.routes.complete()
    extra = {} if guards is None else dict(guardTests=len(model.all_guards),feasible=model.feasible)
    if model.routes and model.routes.control_count:
        extra["controlCalls"] = model.routes.control_count
    if model.flags:
        extra["booleanMask"] = model.boolean_mask
    if masks:
        extra.update(origins=model.inputs.origins,variableMasks=masks,
                     jointOnly=[n==2 and not m for n,m in zip(counts,masks,strict=True)])
    if model.projected:
        extra["projectedStates"] = model.projected
    return dict(**extra,**model.evidence(),outcomes=[("unreachable","stable","variable")[n] for n in counts],cardinality=counts,
                influence=[n==2 for n in counts],fixedCases=fixed,usedMask=model.inputs.used,
                repeated=repeats,callerCases=len(counts),combinations=model.count,transformations=model.max_maps)
