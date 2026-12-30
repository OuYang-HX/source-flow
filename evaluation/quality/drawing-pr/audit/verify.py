"""Run from audit/. Optional JSONL path for an independent rerun."""
import sys, hashlib, json
from pathlib import Path
from statistics import median

def check(ok, detail):
    if not ok:
        raise ValueError(detail)

def digest(b):
    return hashlib.sha256(b).hexdigest()

for root in (Path('.'),Path('..')):
    for line in (root/'freeze.sha256').read_text().splitlines():
        h,p=line.split('  ')
        check(digest((root/p).read_bytes())==h,p)

sys.path.insert(0,'..')
import render
check(Path('../cases.json').read_bytes()==render.inputs(),'inputs')
records=iter(map(json.loads,Path(sys.argv[1] if len(sys.argv)>1 else 'raw.jsonl').read_bytes().splitlines()))
print('case mode edit_ns full_ns median_full_over_edit wins faster clone_ns discover_ns')
for c in render.generate():
    name=c['id']
    source,base=render.sketch(int(name.split('-')[1]),'base')
    check(source==c['before'],name)
    answers={}
    rows=[]
    for mode in ('both','cached','probe'):
        times={True:[],False:[]}
        for i in range(25):
            for flag in ((True,False) if i==0 or i%2 else (False,True)):
                r=next(records)
                check((r['id'],r['round'])==(name,i) and r['ok'] is True and 'error' not in r,r)
                check(type(r['ns']) is int and r['ns']>0,r)
                if i:
                    times[flag].append(r['ns'])
                if mode=='probe':
                    check(r['clone'] is flag and 'mode' not in r,r)
                    continue
                check(r['mode']==mode and r['edit'] is flag,r)
                for k,expected in [('before',base),('after',c['expected'])]:
                    if i==0:
                        b=r[k+'_bytes'].encode()
                        check(json.loads(b)==expected and answers.setdefault(k,digest(b))==digest(b),name)
                    check(r[k]==answers[k],name)
        x,y=times[True],times[False]
        if mode=='probe':
            for row in rows:
                print(*row,median(x),median(y))
        else:
            ratio=median(b/a for a,b in zip(x,y))
            wins=sum(a<b for a,b in zip(x,y))
            rows.append([name,mode,median(x),median(y),round(ratio,4),wins,ratio>=1.1 and wins>=18])
check(not list(records),'trailing data')
