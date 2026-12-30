"""Generate single-splice edits with template-authored data edges."""
import json
from pathlib import Path

def sketch(count, variant):
    buf = bytearray()
    rows = []
    def add(text):
        start = len(buf)
        buf.extend(text.encode())
        return [start, len(buf)]
    nl = '\r\n' if variant == 'lines' else '\n'
    add('class Pad {/*画*/' + nl)
    for i in range(count):
        if variant == 'drop' and i == 0:
            continue
        if variant == 'lines' and i == 1:
            add('// 线条 ✏️' + nl + '/*笔*/')
        add(f'void pen{i}(int ')
        p = add('w')
        add('){int ')
        d = add('x')
        add('=')
        r = add('w')
        add('+1;')
        graph = [[p, True, []], [d, False, [[r,p]]]]
        last = d
        if variant == 'insert' and i == 1:
            last = add('x')
            add('=')
            left = add('x')
            add('+')
            right = add('w')
            add(';')
            graph.append([last, False, [[left,d],[right,p]]])
        if variant == 'limit':
            add('x=x+1;' * 64)
        if variant != 'clear':
            start = len(buf)
            add('drawWidth(')
            if variant == 'local' and i == count//2:
                cap = add('w')
                graph = graph[:1]
                last = p
            else:
                cap = add('x')
            add(')')
            row = dict(hit=[start,len(buf)], cap=cap)
            if variant == 'limit':
                row.update(status='Exhausted')
            else:
                row.update(status='Solved', last=last, graph=graph)
            rows.append(row)
            add(';')
        add('}' + nl)
    add('}')
    return buf.decode(), rows

def generate():
    for count in (2,12,48):
        for kind in ('local','insert','drop','lines','clear','limit'):
            n = 1 if kind == 'limit' else count
            if kind == 'limit' and count != 2:
                continue
            before,_ = sketch(n,'base')
            after,expected = sketch(n,kind)
            lo = 0
            while before[lo] == after[lo]:
                lo += 1
            tail = 0
            while tail < min(len(before),len(after))-lo and before[-1-tail] == after[-1-tail]:
                tail += 1
            yield dict(id=f'{kind}-{n}',before=before,after=after,
                       pos=len(before[:lo].encode()),delete=len(before[lo:len(before)-tail].encode()),
                       insert=after[lo:len(after)-tail],expected=expected)

def inputs():
    return (json.dumps(list(generate()),ensure_ascii=False,indent=1)+'\n').encode()
if __name__ == '__main__':
    with Path('cases.json').open('xb') as f:
        f.write(inputs())
