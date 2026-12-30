"""Run with candidate on PYTHONPATH and --capture, or offline with no flags."""
from boolean_variants import OUT, score
import json
import re
import sys
from collections import Counter


def normalize(c,r):
    if 'exception' in r:
        return dict(rejected=r['exception']=='ValueError' and c['id'].endswith('duplicate'))
    f = r['facts']['boolean_outcomes']
    if not f['complete']:
        return dict(rejected=f.get('verdict')=='unknown' and bool(f.get('reasons')))
    result = {k:f.get(k) for k in ('verdict','counts','witnesses','essential')}
    sql = c['file'].endswith('.sql')
    expected = []
    for i,x in enumerate(c['inputs']):
        for m in re.finditer(r'\b'+x['name']+r'\b',c['src']):
            role = 'column' if sql else 'parameter' if m.start()<c['start'] else 'read'
            expected.append((c['file'],role,i,m.start(),m.end(),1+c['src'][:m.start()].count('\n')))
    found = [(e['file'],e['role'],e['index'],e['byteOffset']['start'],
              e['byteOffset']['end'],e['line']) for e in f['evidence']]
    if sorted(expected)==sorted(found) and found:
        result['evidence'] = [r['file'],r['byteOffset']['start'],r['byteOffset']['end']]
    return result


def run(c):
    from jstring import Inspector
    try:
        return Inspector({c['file']:c['src']}).assess(
            c['file'],c['start'],c['end'],fact='boolean_outcomes',contract={'inputs':c['inputs']})
    except Exception as e:
        return dict(exception=type(e).__name__,message=str(e))


def main(capture):
    cases = json.loads((OUT/'cases.json').read_text())
    logs = []
    for order in ('forward','reverse'):
        path = OUT/(order+'.json')
        rows = [] if capture else json.loads(path.read_text())
        counts = Counter()
        for i,c in enumerate(cases):
            raw = run(c) if capture else rows[i]['raw']
            normalized = normalize(c,raw)
            item = dict(id=c['id'], raw=raw, normalized=normalized, **{'pass':score(c,normalized)})
            counts[(c['file'],bool(c['expected']),item['pass'])]+=1
            if capture:
                rows.append(item)
            else:
                assert rows[i]==item
        assert len(rows)==len(cases)
        if capture:
            with path.open('x') as stream:
                json.dump(rows,stream,indent=1)
        print(order,counts)
        logs.append(rows)
        cases.reverse()
    print('differences',sum(a!=b for a,b in zip(logs[0],reversed(logs[1]))))


if __name__=='__main__':
    main(sys.argv[1:]==['--capture'])
