"""Couple two anonymous guard alphabets during a paired review only."""
from collections import Counter
from .range_program import need
from .word_effects import _limit
from .word_lengths import UNITS,width


# Counts of Unicode scalar values in each native length class.
_SIZES = {"utf8":(128,1920,61440,1048576),"utf16":(63488,1048576),"scalar":(1112064,)}


class Alphabet:
    def __init__(self,fact,options,texts,names,lang,token):
        self.unit = unit = UNITS[lang]
        self.names = names
        proof = fact["proof"]
        ids = {}
        for word,labels in zip(texts,proof["joint"]["words"],strict=True):
            for c,n in zip(word,labels,strict=True):
                need(ids.setdefault(c,n)==n)
        effects = {tuple(g):i for i,g in enumerate(proof["generators"])}
        columns = {c:i for i,c in enumerate(options["alphabet"])}
        table = options["transitions"]
        def generator(i):
            return effects[tuple(row[i] for row in table)]
        letters = options.get("letters")
        self.defaults = None
        if letters is None:
            self.defaults = [generator(len(columns)+(i if "_lengthUnit" in options else 0))
                             for i in range(len(_SIZES[unit]))]
        self.symbols = {}
        for c in dict.fromkeys([*columns,*ids,*(letters or "")]):
            size = width(c,unit)
            fallback = len(columns)+(size-1 if "_lengthUnit" in options else 0)
            g = -1 if letters is not None and c not in letters else generator(columns.get(c,fallback))
            self.symbols[token(c)] = size,g,ids.get(c,-1)

    def entry(self,key,size):
        if key in self.symbols:
            return self.symbols[key][1:]
        return (-1 if self.defaults is None else self.defaults[size-1]),-1


def pair(a,b):
    """Rows identify one symbol in both machines. Two fresh representatives
    suffice when all remaining symbols have exactly the same two actions.
    """
    need(a.unit==b.unit and (a.defaults is None)==(b.defaults is None))
    remaining = list(_SIZES[a.unit])
    rows = []
    for k in sorted(a.symbols.keys()|b.symbols.keys()):
        size = (a.symbols.get(k) or b.symbols[k])[0]
        remaining[size-1] -= 1
        g,x = a.entry(k,size)
        h,y = b.entry(k,size)
        if g!=-1 or x!=-1 or y!=-1:
            rows.append([g,h,x,y])
    if a.defaults is not None:
        for i,count in enumerate(remaining):
            need(count>=0)
            rows.extend([a.defaults[i],b.defaults[i],-1,-1] for _ in range(min(count,2)))
    return dict(owners=[a.names,b.names],symbols=rows)


def verify(rows,models):
    """Check both projections, every literal token and the capped cardinality
    of each input symbol class before solving the synchronous product.
    """
    need(type(rows) is list and 1<=len(rows)<=400)
    symbols = []
    for i,row in enumerate(rows):
        need(type(row) is list and len(row)==4 and all(type(x) is int and x>=-1 for x in row))
        g,h,x,y = row
        need((g<0)==(h<0) and (g>=0 or x>=0 or y>=0))
        if g>=0:
            symbols.append((g,h,i))
    for j,model in enumerate(models):
        counts,rename = Counter(),{}
        used = {c for word in model.literal_words.values() for c in word}
        for i,row in enumerate(rows):
            g,label = row[j],row[2+j]
            need(g<len(model.generators))
            if g>=0:
                counts[g] += 1
            if label>=0:
                need(label in used and label not in rename)
                if label<len(model.generators):
                    need(g==label and model.weights[g]==1)
                elif g>=0:
                    need(model.weights[g]==2 and list(model.generators[g])==model.extra_actions[label-len(model.generators)])
                rename[label] = i
        need(used==rename.keys() and [min(2,counts[i]) for i in range(len(model.generators))]==model.weights)
        model.literal_words = {k:tuple(rename[c] for c in word) for k,word in model.literal_words.items()}
    return symbols


def classes(models,symbols,spend):
    """Keep up to three witnesses per state, including the empty word."""
    initial = tuple(tuple(range(model.width)) for model in models)
    seen,queue = {initial:[()]},[(initial,())]
    letters = {}
    for i,j,c in symbols:
        key = models[0].generators[i],models[1].generators[j]
        values = letters.setdefault(key,[])
        if len(values)<3:
            values.append(c)
    for state,word in queue:
        spend(sum(map(len,state))*len(letters))
        for generators,tokens in letters.items():
            target = tuple(tuple(g[n] for n in part) for g,part in zip(generators,state,strict=True))
            words = seen.setdefault(target,[])
            _limit(len(seen)<=256)
            for token in tokens[:3-len(words)]:
                after = word+(token,)
                words.append(after)
                queue.append((target,after))
    return [(tuple(tuple(1<<i for i in part) for part in state),tuple(words)) for state,words in seen.items()]
