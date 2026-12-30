"""Offline review. Optional argument selects a fresh JSONL run."""
import hashlib
import json
from pathlib import Path
from statistics import median
import sys
import render

def require(ok, context):
    if not ok:
        raise ValueError(context)

def verify(raw):
    files = ['protocol.md','Cargo.lock','Cargo.toml','src/main.rs','width.yml','cases.json','render.py']
    expected = ''.join(hashlib.sha256(Path(f).read_bytes()).hexdigest()+'  '+f+'\n' for f in files)
    require(Path('freeze.sha256').read_text() == expected, 'registration')
    require(Path('cases.json').read_bytes() == render.inputs(), 'inputs')
    records = iter(map(json.loads, raw.splitlines()))
    count = 0
    table = []
    for case in render.generate():
        name = case['id']
        before, p = case['before'].encode(), case['pos']
        after = before[:p] + case['insert'].encode() + before[p+case['delete']:]
        require(after == case['after'].encode(), name)
        count += len(case['expected'])
        digest = None
        ratios = []
        for i in range(25):
            times = {}
            for edit in ((True,False) if i == 0 or i%2 else (False,True)):
                r = next(records)
                require((r['id'],r['round'])==(name,i) and r['edit'] is edit and r['ok'] is True, name)
                require(type(r['ns']) is int and r['ns'] > 0, name)
                times[edit] = r['ns']
                if i == 0:
                    answer = r['bytes'].encode()
                    require(json.loads(answer)==case['expected'], name)
                    digest = digest or hashlib.sha256(answer).hexdigest()
                    require(hashlib.sha256(answer).hexdigest()==digest, name)
                require(r['digest']==digest, name)
            if i:
                ratios.append(times[False]/times[True])
        wins = sum(x>1 for x in ratios)
        table.append((name, round(median(ratios),3), wins, median(ratios)>=1.10 and wins>=18))
    require(list(records)==[], 'extra records')
    return count, table

if __name__ == '__main__':
    count, table = verify(Path(sys.argv[1] if len(sys.argv)>1 else 'raw.jsonl').read_bytes())
    print(count, 'hits')
    print('case median_full_over_edit edit_wins faster')
    for row in table:
        print(*row)
