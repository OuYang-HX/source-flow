"""Frozen painting-class exercises. No compiler, SQL runtime or engine in replay."""
import argparse
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent / 'results' / 'sql_range_exercises'
CLASSES = dict(i='INTEGER', t='TEXT', r='REAL', b='BLOB', n='NULL')
AFF = dict(I='INTEGER', T='TEXT', N='NUMERIC', R='REAL', B='BLOB')
# Affinity, token, logical stored class, permitted class(es).
LESSONS = [
    [('I', "'007'", 'i', 'i')],
    [('R', "8", 'r', 'it'), ('T', "'朱红'", 't', 't')],
    [('B', "'墨'", 't', 'b'), ('N', "'008'", 'i', 'ir'), ('T', "9", 't', 'i')],
    [('T', "'蓝绿'", 't', 't'), ('R', "'0004'", 'r', 'r'), ('I', "'red'", 't', 'i'), ('B', '5', 'i', 'ti')],
    [('N', "'blue'", 't', 't'), ('B', "'004'", 't', 'i'), ('R', 'NULL', 'n', 'rn'), ('I', '12', 'i', 'r')],
    [('B', 'NULL', 'n', 'b'), ('T', "'白'", 't', 't'), ('N', '3', 'i', 't')],
    [('R', "'green'", 't', 'r'), ('I', 'NULL', 'n', 'in')],
    [('T', "'浅黄'", 't', 'i')],
    [('N', 'NULL', 'n', 'in'), ('T', 'NULL', 'n', 't'), ('B', "'青'", 't', 't'), ('I', "'002'", 'i', 't')],
    [('R', '7', 'r', 'r'), ('R', "'007'", 'r', 'i'), ('B', "'007'", 't', 't')],
    [('I', "'orange'", 't', 'it'), ('N', "'orange'", 't', 'ir')],
    [('B', '6', 'i', 'b'), ('T', '6', 't', 't'), ('N', '6', 'i', 'i'), ('R', '6', 'r', 'i')],
    [('T', "'0009'", 't', 'it'), ('I', "'0009'", 'i', 'i'), ('N', "'0009'", 'i', 'r')],
    [('T', "'紫罗兰'", 't', 't'), ('B', "'紫罗兰'", 't', 'ib'), ('R', "'red'", 't', 't'), ('I', '2', 'i', 'it')],
    [('N', "'0'", 'i', 't'), ('R', "'000'", 'r', 'r')],
]
NEGATIVE = [
    'INSERT INTO DoTs (HuE) VALUES (1),(2)',
    "INSERT INTO DoTs (HuE) VALUES (upper('red'))",
    'INSERT INTO DoTs (HuE) VALUES (2); INSERT INTO DoTs (HuE) VALUES (3)',
    'INSERT INTO DoTs (HuE) SELECT 6',
    'INSERT INTO DoTs (HuE) VALUES (1 + 2)',
    'INSERT INTO DoTs (HuE) VALUES (abs(4))',
]


def equal(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(map(equal, a, b))
    return a == b


def pos(source, start, end):
    return {'line': 1 + source.count('\n', 0, start),
            'byteOffset': {'start': len(source[:start].encode()),
                           'end': len(source[:end].encode())}}


def exercises():
    for idx, row in enumerate(LESSONS, 1):
        names = ['HuE', 'TiNt', 'BrUsh', 'PaLeTte']
        names = (names[idx % 4:] + names[:idx % 4])[:len(row)]
        table = ['DoTs', 'dOTs'][idx % 2]
        source = '\n' * (idx % 3) + 'INSERT INTO '
        table_start = len(source)
        source += table + ' ('
        columns = {}
        expected = {}
        locations = []
        for j, (name, (aff, _, _, allowed)) in enumerate(zip(names, row)):
            if j:
                source += ',\n  ' if idx % 2 else ', '
            locations.append(len(source))
            source += name
            columns[name.lower()] = AFF[aff]
            expected[name.lower()] = [CLASSES[x] for x in allowed]
        source += ')\nVALUES ('
        values = []
        for j, (_, token, _, _) in enumerate(row):
            if j:
                source += ',\n  ' if idx % 3 else ', '
            values.append(len(source))
            source += token
        source += ');\n'
        file = f'lesson{idx:02}.sql'
        contract = {'table': 'dots', 'columns': columns, 'expected': expected,
                    'write': 'sqlite-ordinary-insert'}
        for j, (aff, token, stored, allowed) in enumerate(row):
            def mark(role, offset, literal):
                return dict(file=file, role=role, **pos(source, offset, offset + len(literal)))
            evidence = [mark('sql-table', table_start, table),
                        mark('sql-column', locations[j], names[j]),
                        mark('sql-value', values[j], token)]
            kind = 't' if token.startswith("'") else 'n' if token == 'NULL' else 'i'
            fact = dict(complete=True, reasons=[], evidence=evidence, table='dots',
                        column=names[j].lower(), ordinal=j+1, affinity=AFF[aff],
                        inputClass=CLASSES[kind], storageClass=CLASSES[stored],
                        comparison='within' if stored in allowed else 'outside')
            yield make_case(file, source, values[j], token, contract, fact)
    for j, (source, token) in enumerate(zip(NEGATIVE, ['1', "'red'", '2', '6', '1', '4'])):
        contract = dict(table='dots', columns={'hue': AFF['I']}, expected={'hue': [CLASSES['i']]},
                        write='sqlite-ordinary-insert')
        yield make_case(f'guard{j}.sql', source, source.index(token), token, contract,
                        dict(complete=False, comparison='unknown'))


def make_case(file, source, offset, token, contract, fact):
    return dict(source=source, contract=contract, oracle=dict(file=file, language='sql',
                **pos(source, offset, offset+len(token)), facts={'storage_values': fact}))


def check(case, answer):
    wanted = case['oracle']
    if type(answer) is not dict:
        return ['response']
    errors = [k for k in wanted if k != 'facts' and not equal(wanted[k], answer.get(k))]
    facts = answer.get('facts')
    got = facts.get('storage_values') if type(facts) is dict else None
    if type(got) is not dict:
        return errors + ['fact']
    truth = wanted['facts']['storage_values']
    errors.extend(k for k in truth if k != 'evidence' and not equal(got.get(k), truth[k]))
    if not truth['complete']:
        reasons = got.get('reasons')
        if type(reasons) is not list or not reasons or not all(type(r) is str and r.strip() for r in reasons):
            errors.append('reasons')
        if got.get('storageClass') is not None:
            errors.append('storageClass')
        return errors
    records = got.get('evidence')
    for item in truth['evidence']:
        matches = [r for r in records if type(r) is dict and r.get('role') == item['role']] if type(records) is list else []
        if len(matches) != 1 or any(not equal(v, matches[0].get(k)) for k, v in item.items()):
            errors.append(item['role'])
    return errors


def score(cases, responses):
    rows = []
    for i, (case, pair) in enumerate(zip(cases, responses, strict=True)):
        first, repeat = pair
        errors = check(case, first)
        if not equal(first, repeat):
            errors.append('unstable')
        rows.append(dict(index=i, group='decision' if case['oracle']['facts']['storage_values']['complete']
                         else 'guard', errors=errors))
    return dict(total=len(rows), stable=sum('unstable' not in r['errors'] for r in rows),
                groups={g: dict(total=len(items), passed=sum(not r['errors'] for r in items))
                        for g in ('decision', 'guard') for items in [[r for r in rows if r['group'] == g]]},
                rows=rows)


def collect(cases):
    from jstring import Inspector

    def query(c):
        a = c['oracle']
        b = a['byteOffset']
        try:
            return Inspector({a['file']: c['source']}).assess(
                a['file'], b['start'], b['end'], fact='storage_values', contract=copy.deepcopy(c['contract']))
        except Exception as exc:
            return dict(exception=type(exc).__name__, detail=str(exc))
    return [[query(c), query(c)] for c in cases]


def save(name, data):
    with (ROOT / (name + '.json')).open('x', encoding='utf8') as stream:
        print(json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2), file=stream)


def read(name):
    return json.loads((ROOT / (name + '.json')).read_text(encoding='utf8'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['prepare', 'collect', 'replay'])
    mode = parser.parse_args().mode
    if mode == 'prepare':
        save('cases', list(exercises()))
    else:
        cases = read('cases')
        if not equal(cases, list(exercises())):
            raise ValueError('case drift')
        if mode == 'collect':
            save('responses', collect(cases))
        report = score(cases, read('responses'))
        if mode == 'collect':
            save('score', report)
        if not equal(report, read('score')):
            raise ValueError('score drift')
        print({k: v for k, v in report.items() if k != 'rows'})
