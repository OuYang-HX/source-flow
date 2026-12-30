"""Pre-registered data, independent numeric oracle, collection and scoring."""
from pathlib import Path
from itertools import product
from hashlib import sha256
import json
from .call_budget_panel_rules import select

HERE = Path(__file__).resolve().parent
OUT = HERE / 'results/call_budget_panel'
LANG = dict(java='java',python='py',javascript='js',typescript='ts',tsx='tsx',
            arkts='ets',c='c',cpp='cpp',go='go',rust='rs')
ROLES = dict(client=('mixPalette','readSwatch'), server=('paintMosaic','readTile'))


def plans(side, loops):
    # (guard, calls if true, calls if false, exits if true)
    a, b = ('warm','bright') if not side else ('bright','warm')
    n = 8 * side
    yield [(None,1+n,0,False)], 1+n
    yield [(None,2+n,0,False)], n
    yield [(a,2+n,1,False)], 1
    yield [(a,1,0,False),(b,3+n,0,False)], 2
    yield [(a,2,1,False),(a,0,2+n,False)], 3+n
    yield [(None,1,0,False),(a,2+n,0,True),(None,3,0,False)], 2
    yield [(a,1,0,True),(a,5+n,0,False),(None,1,0,False)], 1
    yield [(a,3+n,1,False),(b,2,2,False)], 3
    yield [(a,1+n,0,False),(a,2,0,False),(None,1,0,False)], 1
    yield [('unbounded',1+side,0,False)], 2
    if loops:
        yield [('repeat',2+side,0,False)], 6
        yield [(b,1,0,True),('repeat',1+side,0,False)], 2


def compare(low, high, limit):
    return ('within-limit' if high <= limit else
            'over-limit' if low > limit else 'crosses-limit')


def oracle(plan, limit):
    if plan[0][0] == 'unbounded':
        return dict(complete=False, comparison='unknown')
    counts = []
    for warm, bright in product((False,True), repeat=2):
        flags = {'warm':warm,'bright':bright,None:True,'repeat':True}
        total = 0
        for guard, yes, no, exits in plan:
            if flags[guard]:
                total += yes * (3 if guard == 'repeat' else 1)
                if exits:
                    break
            else:
                total += no
        counts.append(total)
    lo, hi = min(counts), max(counts)
    return dict(complete=True,minCount=str(lo),maxCount=str(hi),
                comparison=compare(lo, hi, limit))


def render(lang, name, target, plan):
    py = lang == 'python'
    prefix = {'java':'class Studio {\n','go':'package studio\n',
              'c':'#include <stdbool.h>\n'}.get(lang,'')
    prefix += ('#' if py else '//') + ' 色卡\n'
    signature = {
        'java':f'void {name}(boolean warm, boolean bright)',
        'python':f'def {name}(warm: bool, bright: bool)',
        'javascript':f'function {name}(warm, bright)',
        'go':f'func {name}(warm bool, bright bool)',
        'rust':f'fn {name}(warm: bool, bright: bool)',
        'c':f'void {name}(bool warm, bool bright)',
        'cpp':f'void {name}(bool warm, bool bright)',
    }.get(lang,f'function {name}(warm: boolean, bright: boolean): void')
    src = prefix + signature + (':\n' if py else ' {\n')
    sites = []
    term = '' if py or lang == 'go' else ';'

    def emit(count, level):
        nonlocal src
        for _ in range(count):
            src += '    ' * level
            start = len(src.encode())
            src += target + '()'
            sites.append(dict(start=start,end=len(src.encode())))
            src += term + '\n'

    src += '    markCanvas()' + term + '\n'
    for guard, yes, no, exits in plan:
        if guard is None:
            emit(yes,1)
            continue
        if guard == 'repeat':
            head = 'for i in range(3)' if py else 'for (int i = 0; i < 3; i++)'
        else:
            keyword = 'while' if guard == 'unbounded' else 'if'
            if keyword == 'while' and lang == 'go':
                keyword = 'for'
            expr = 'warm' if guard == 'unbounded' else guard
            head = keyword + ' ' + (expr if py or lang in ('go','rust') else '('+expr+')')
        src += '    ' + head + (':\n' if py else ' {\n')
        emit(yes,2)
        if exits:
            src += '        return' + term + '\n'
        if no:
            if not yes and py:
                src += '        pass\n'
            src += '    ' + ('else:\n' if py else '} else {\n')
            emit(no,2)
        if not py:
            src += '    }\n'
    src = src.rstrip() if py else src + '}'
    span = dict(start=len(prefix.encode()),end=len(src.encode()))
    return src + ('\n}\n' if lang == 'java' else '\n'), span, sites


def cases():
    for lang, ext in LANG.items():
        for side, (role,(name,target)) in enumerate(ROLES.items()):
            for i,(plan,limit) in enumerate(plans(side,lang in ('java','python'))):
                source, span, sites = render(lang,name+str(i),target,plan)
                yield dict(file=f'{role}_{lang}_{i}.{ext}',language=lang,role=role,
                           source=source,span=span,sites=sites,maximum=limit,
                           truth=oracle(plan,limit))


def locate(row):
    entries, hits = select(row['language'],row['source'])
    expected = dict(**row['span'], sites=row['sites'])
    actual = [s for hit in hits for s in hit['sites']]
    return dict(file=row['file'],entries=entries,hits=hits,
                entryExact=entries == [row['span']],
                missing=[s for s in row['sites'] if s not in actual],
                extra=[s for s in actual if s not in row['sites']],
                exact=hits == [expected] and entries == [row['span']])


def lines(rows):
    return ''.join(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n' for r in rows)


def read(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines()]


def manifest():
    files = [HERE/'call_budget_panel.py', HERE/'call_budget_panel_rules.py',
             HERE/'call_budget_panel.md', HERE.parents[1]/'tests/test_call_budget_panel.py',
             OUT/'cases.jsonl', OUT/'selection.jsonl', OUT/'summary.json']
    return ''.join(f'{sha256(f.read_bytes()).hexdigest()}  {f.relative_to(HERE.parents[1])}\n'
                   for f in files)


def freeze():
    from collections import Counter
    rows = list(cases())
    selections = list(map(locate,rows))
    summary = {}
    for role in ROLES:
        group = [r for r in rows if r['role']==role]
        matches = [m for m,r in zip(selections,rows) if r['role']==role]
        summary[role] = dict(cases=len(group),sites=sum(len(r['sites']) for r in group),
                             comparison=Counter(r['truth']['comparison'] for r in group),
                             entries=sum(m['entryExact'] for m in matches),
                             exact=sum(m['exact'] for m in matches),
                             missing=sum(len(m['missing']) for m in matches),
                             extra=sum(len(m['extra']) for m in matches))
    OUT.mkdir(exist_ok=True,parents=True)
    def save(name,data):
        path = OUT/name
        if path.exists():
            if path.read_bytes() != data.encode():
                raise ValueError(f'frozen data differs: {name}')
        else:
            with path.open('xb') as f:
                f.write(data.encode())
    save('cases.jsonl',lines(rows))
    save('selection.jsonl',lines(selections))
    save('summary.json',json.dumps(summary,indent=2,sort_keys=True)+'\n')
    save('SHA256SUMS',manifest())
    print((OUT/'summary.json').read_text())


def frozen():
    if manifest() != (OUT/'SHA256SUMS').read_text():
        raise ValueError('panel integrity failure')
    return zip(read(OUT/'cases.jsonl'),read(OUT/'selection.jsonl'),strict=True)


def collect(Inspector, path):
    with Path(path).open('x') as output:
        for row, sel in frozen():
            file = row['file']
            records = []
            for hit in sel['hits']:
                try:
                    contract = dict(sites=hit['sites'],maximum=row['maximum'])
                    result = Inspector({file:row['source']}).assess(
                        file,hit['start'],hit['end'],fact='call_totals',contract=contract)
                    records.append(dict(result=result))
                except Exception as exc:
                    records.append(dict(error=repr(exc)))
            output.write(lines([dict(file=file,records=records)]))


def judge(row, fact):
    truth = row['truth']
    if fact.get('complete') is not truth['complete']:
        return 'completeness'
    if any(fact.get(k) != v for k,v in truth.items()):
        return 'bounds-or-comparison'
    if not truth['complete']:
        return 'pass' if fact.get('reasons') else 'missing-reasons'
    src = row['source'].encode()
    expected = [(row['file'],1+src[:s['start']].count(b'\n'),s['start'],s['end'])
                for s in row['sites']]
    actual = [(e['file'],e['line'],e['byteOffset']['start'],e['byteOffset']['end'])
              for e in fact['evidence'] if e['role']=='call']
    if any(type(i) is not int for a in actual for i in a[1:]):
        return 'evidence'
    return 'pass' if sorted(expected)==sorted(actual) else 'evidence'


def score(path):
    from collections import Counter
    counts = {r:Counter() for r in ROLES}
    details = []
    for (row, sel), raw in zip(frozen(),read(path),strict=True):
        if raw['file'] != row['file']:
            raise ValueError('record order mismatch')
        try:
            record, = raw['records']
            verdict = judge(row,record['result']['facts']['call_totals'])
        except (ValueError, KeyError, TypeError, AttributeError):
            verdict = 'invalid-result'
        if not sel['exact']:
            verdict = 'selection'
        counts[row['role']][verdict] += 1
        details.append(dict(file=row['file'],verdict=verdict))
    return dict(counts=counts,details=details,unconditionalQueue=len(details))


if __name__ == '__main__':
    import argparse
    from importlib import import_module
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='action',required=True)
    sub.add_parser('freeze')
    capture = sub.add_parser('collect')
    capture.add_argument('module',help='module exporting Inspector')
    capture.add_argument('raw')
    sub.add_parser('score').add_argument('raw')
    args = parser.parse_args()
    if args.action == 'freeze':
        freeze()
    elif args.action == 'collect':
        collect(import_module(args.module).Inspector,args.raw)
    else:
        print(json.dumps(score(args.raw),sort_keys=True))
