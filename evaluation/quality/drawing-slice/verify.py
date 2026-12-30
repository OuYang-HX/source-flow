"""Recompute comparison and paired statistics with only the standard library."""
import json,sys,hashlib
from pathlib import Path
from statistics import median
from register import check,digest,generate

def span(node):
    b=node['byteOffset']
    return [b['start'],b['end']]

def normalize(record,cap):
    s,r=record['slice'],record['reaching']
    if not s.get('complete') or not r.get('complete'):
        return None
    def index(rows):return {v['id']:v for v in rows}
    uses=index(s['uses']);defs=index(s['definitions'])
    root,=s['roots']
    other,=r['selectedUses']
    if span(uses[root])!=cap or span(index(r['uses'])[other])!=cap:return None
    rd,=r['reachingDefinitions']
    last=span(index(r['definitions'])[rd])
    def edge(i):
        u=uses[i]
        if u['mayBeUnassigned']:raise ValueError()
        d,=u['definitions']
        return [span(u),span(defs[d])]
    if edge(root)[1]!=last:raise ValueError()
    graph=sorted([span(d),d['kind']=='parameter',sorted(edge(i) for i in d['inputUses'])] for d in defs.values())
    return dict(status='Solved',cap=cap,last=last,graph=graph)

def verify(out):
    check()
    v=json.loads((out/'versions.json').read_bytes())
    assert v['source']==digest('src/main.rs') and v['freeze']==digest('freeze.json')
    lines=(out/'rust.jsonl').read_bytes().splitlines()
    assert len(lines)==51
    rows=json.loads(lines[-1])
    h=hashlib.sha256(lines[-1]).hexdigest()
    times=[[],[]]
    for j,line in enumerate(lines[:-1]):
        t=json.loads(line); i=j//2
        again=bool((j%2) ^ (i>0 and i%2==0))
        assert t['round']==i and t['again']==again and t['ns']>0 and t['sha256']==h
        if i:times[again].append(t['ns']/1e6)
    ratios=[b/a for a,b in zip(*times)]
    cases=generate()
    py=json.loads((out/'python.json').read_bytes())
    assert cases.keys()==py.keys()==rows.keys()
    errors=[]; comp={k:[] for k in ('equal','different','unavailable','outside')}
    for name,case in cases.items():
        expected=case['hits']
        if rows[name]!=expected:errors.append(name)
        assert len(py[name])==len(expected)
        for i,(hit,p) in enumerate(zip(expected,py[name])):
            tag=f'{name}/{i}'
            if hit['status']!='Solved':
                comp['outside'].append(tag)
                continue
            try:actual=normalize(p,hit['cap'])
            except (ValueError,KeyError,TypeError):actual=None
            kind='unavailable' if actual is None else 'equal' if actual==hit else 'different'
            comp[kind].append(tag)
    return dict(files=len(cases),hits=sum(map(len,rows.values())),rust_errors=errors,python_vs_oracle=comp,
                median_ms=list(map(median,times)),ratio_min_median_max=[min(ratios),median(ratios),max(ratios)],
                single_wins=sum(r>1 for r in ratios))
if __name__=='__main__':
    assert __debug__
    result=verify(Path(sys.argv[1] if len(sys.argv)>1 else 'run'))
    print(json.dumps(result,indent=2))
    if result['rust_errors'] or result['python_vs_oracle']['different']:sys.exit(1)
