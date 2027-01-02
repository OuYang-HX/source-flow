"""Compare complete words after resolving all conditional reads on one input.

Singleton classes have exact anonymous spellings. A class with two or more
spellings is represented by its own opaque symbol, shared across all copies.
"""
from itertools import product
from math import prod

from .decision_errors import Unsupported
from .joint_words import _concat
from .word_effects import _ROWS, _limit, _need
from .word_projection import group_tests


def _selected(model,code,roots,row):
    live,chosen = set(roots),{}
    model.spend(len(code))
    for k in reversed(code):
        if k not in live:
            continue
        refs = code[k]
        if k in model.predicates:
            # The predicate was computed at its own statement. Do not
            # reinterpret its text operands as Boolean copies at the use.
            refs = ()
        if k in model.joined_reads:
            start,table = model.joined_reads[k]
            pos = table[(row>>start) & (len(table)-1)]
            _need(pos is not None)
            refs = (refs[pos],)
        live.update(refs)
        chosen[k] = refs
    return {k:chosen[k] for k in reversed(chosen)}


def _support(start,table):
    """Decision bits that can change a chosen edge or an activation."""
    return {start+i for i in range(len(table).bit_length()-1)
            if any(table[r]!=table[r^(1<<i)] for r in range(len(table)))}


def _order(model,code):
    # A caller predicate can test a helper result even when the helper's
    # tests are encoded later in the receipt. Resolve data and control
    # dependencies before consulting the selected value.
    dependencies = {}
    for key,refs in code.items():
        use = set().union(*(dependencies[k] for k in refs))
        if key in model.joined_reads:
            use.update(_support(*model.joined_reads[key]))
        if key in model.predicates:
            use.update(_support(*model.predicates[key]))
        dependencies[key] = use
    rows = []
    for (k,_,_),(offset,active,mask) in zip(model.guards,model.test_reach,strict=True):
        rows.append(dependencies[k]|_support(offset,[bool(active & (1<<i)) for i in range(mask+1)]))
    pending = set(range(len(rows)))
    order = []
    while pending:
        ready = [i for i in sorted(pending) if not pending & rows[i]]
        _need(ready)
        order.extend(ready)
        pending.difference_update(ready)
    return order


def _guard_row(model,code,keys,variant,order):
    # There can be a join in an earlier caller, or earlier in this same
    # procedure. Query each actual read under the decisions already made.
    values = {k:value for k,(value,_) in zip(keys,variant,strict=True)}
    row = 0
    for i in order:
        name,start,yes = model.guards[i]
        offset,active,mask = model.test_reach[i]
        if not active & (1<<((row>>offset) & mask)):
            continue
        if i in model.flag_tests:
            from .word_flags import evaluate
            if evaluate(model,_selected(model,code,[name],row),values,name,row):
                row |= 1<<i
            continue
        model.compose(values,_selected(model,code,[name],row),model.width)
        end = values[name][start]
        _need(end.bit_count()==1)
        if end==1<<yes:
            row |= 1<<i
    return row


def _word(model,code,roots,keys,variant,spellings,row):
    words = dict(model.literal_words)
    for j,(key,(effect,count)) in enumerate(zip(keys,variant,strict=True)):
        if spellings[j] is not None:
            words[key] = spellings[j][effect] if count==1 else (-key-1,)
    return assemble(model,code,roots,row,words)


def assemble(model,code,roots,row,words):
    for k,refs in _selected(model,code,roots,row).items():
        if k not in words:
            _need(refs or model.nodes[k]["kind"] in ("text-compose","text-join"))
            words[k] = words[refs[0]] if len(refs)==1 else _concat(model,words,refs)
    return _concat(model,words,roots)


def _different(a,b):
    """Can changing just this control word change the concatenation?

    Varying a word that appears on only one side changes exactly one output. If both sides contain a common opaque seam, keep
    uncertainty unless an unambiguous prefix or suffix already distinguishes them.
    """
    if a==b:
        return False
    left,right = {c for c in a if c<0},{c for c in b if c<0}
    if left!=right or not left:
        return True
    for first,second in ((a,b),(reversed(a),reversed(b))):
        for x,y in zip(first,second):
            if x!=y:
                if x>=0 and y>=0:
                    return True
                break
    return None


def solve(model,code,roots):
    _need(model.joint and model.inputs and model.routes and model.routes.joined)
    keys = [k for k in code if k in model.inputs.positions]
    from .word_flags import classify
    flags = classify(model,code,roots) if model.flags else set()
    grouped = None if flags else group_tests(model,code,keys)
    if grouped is None:
        partitions = [None]*len(keys)
        order = _order(model,code)
    else:
        tests,known = grouped
        partitions = [tuple(tests[k]) for k in keys]
    columns = [((False,1),(True,1)) if k in flags else model.classes_for(p)
               for k,p in zip(keys,partitions,strict=True)]
    spellings = [None if k in flags else model.spellings[p] for k,p in zip(keys,partitions,strict=True)]
    size = prod(map(len,columns))
    _limit(model.count+size<=_ROWS)
    model.count += size
    model.spend(size*(len(keys)+1))
    seen = [{} for _ in keys]
    first = None
    varying = unresolved = 0
    several = False
    for variant in product(*columns):
        if grouped is None:
            row = _guard_row(model,code,keys,variant,order)
        else:
            row = known
            for mask,_ in variant:
                row |= mask
        if model.lookups:
            from .word_lookups import check
            check(model,row)
        if model.gate[row]!="1":
            continue
        model.feasible += 1
        word = _word(model,code,roots,keys,variant,spellings,row)
        if first is None:
            first = word
        several |= first!=word
        for i,k in enumerate(keys):
            bit = model.inputs.positions[k]
            if varying & bit:
                continue
            model.spend(len(word)+len(keys))
            if -1-k in word:
                # Within this class the branch is fixed. Changing one
                # participating word changes its first occurrence or total length.
                varying |= bit
                continue
            others = variant[:i]+variant[i+1:]
            previous = seen[i].setdefault(others,word)
            diff = _different(previous,word)
            if diff is None:
                unresolved |= bit
            elif diff:
                varying |= bit
    if unresolved & ~varying:
        raise Unsupported("unresolved equality across conditional text seams")
    number = 0 if first is None else 2 if varying or several else 1
    return number,int(bool(keys and number)),varying
