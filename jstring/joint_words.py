"""A bounded alphabet of equality ids for coupled singleton substitutions."""
from .word_effects import _limit,_need,_state_map

NOTE = ("compare simultaneous singleton choices in written concatenation order, "
        "anonymous literal equality ids, unresolved fixed seams stay unknown")
_MAX_LITERAL = 4096
_MAX_EXTRA = 128


def encode(texts,options,column,proof):
    """Unique input symbols share ids with their own literal occurrences.

    Other literal characters receive fresh equality ids even when their DFA
    columns coincide. An input restricted to 'a' need not admit literal 'b'.
    """
    table = options["transitions"]
    ids = {}
    letters = options.get("letters",options["alphabet"])
    generators = {tuple(g):i for i,g in enumerate(proof["generators"])}
    for ch in letters:
        col = column(ch)
        key = generators[tuple(row[col] for row in table)]
        if proof["symbols"][key]==1:
            ids[ch] = key
    extra,words = [],[]
    _limit(sum(map(len,texts))<=_MAX_LITERAL)
    for text in texts:
        result = []
        for ch in text:
            if ch not in ids:
                _limit(len(extra)<_MAX_EXTRA)
                col = column(ch)
                ids[ch] = len(generators)+len(extra)
                extra.append([row[col] for row in table])
            result.append(ids[ch])
        words.append(result)
    return dict(extra=extra,words=words)


def literal_words(model,proof):
    """Recheck every encoded word against its original transition effect."""
    _need(type(proof) is dict and proof.keys()=={"extra","words"})
    extra,words = proof["extra"],proof["words"]
    _need(type(extra) is list and len(extra)<=_MAX_EXTRA and type(words) is list
          and len(words)==len(model.fixed) and all(_state_map(g,model.width) for g in extra))
    actions = model.generators+extra
    letters = len(model.generators)
    fresh,remaining = letters,_MAX_LITERAL
    result = {}
    for key,word in zip(model.fixed,words,strict=True):
        _need(type(word) is list and len(word)<=remaining)
        remaining -= len(word)
        model.spend(len(word)*model.width)
        state = range(model.width)
        for token in word:
            _need(type(token) is int and 0<=token<len(actions) and token<=fresh
                  and (token>=letters or model.weights[token]==1))
            if token==fresh:
                fresh += 1
            state = [actions[token][s] for s in state]
        _need(tuple(1<<s for s in state)==model.fixed[key])
        result[key] = tuple(word)
    _need(fresh==len(actions))
    return result


def unique(model,trail,first,counts):
    """A class reached by only one spelling has a unique predecessor chain."""
    result = {}
    for key,n in counts.items():
        if n!=1:
            continue
        end = first[key]
        path = []
        while end:
            model.spend()
            end,token = trail[end]
            _need(model.weights[token]==1)
            path.append(token)
        result[key] = tuple(reversed(path))
    return result


def _concat(model,words,refs):
    model.spend(len(refs)+sum(len(words[k]) for k in refs))
    return tuple(v for k in refs for v in words[k])


def compare(model,code,roots,keys,columns,prior,current):
    """Compare as free words. A negative token denotes the same opaque
    unselected word on both visits, never a literal or a moving singleton.
    """
    def spell(variant):
        words = dict(model.literal_words)
        for i,k in enumerate(keys):
            effect,count = variant[i]
            if count==1:
                words[k] = columns[i][effect]
            else:
                words[k] = (-1-k,)
        model.spend(len(code))
        for key,refs in code.items():
            if key not in words:
                words[key] = words[refs[0]] if len(refs)==1 else _concat(model,words,refs)
        return _concat(model,words,roots)

    a,b = spell(prior),spell(current)
    if a==b:
        return False
    # Both have the same number of occurrences of each fixed slot.
    if len(a)!=len(b):
        return True
    for x,y in zip(a,b,strict=True):
        if x!=y:
            return True if x>=0 and y>=0 else None
    raise AssertionError("inconsistent word comparison")
