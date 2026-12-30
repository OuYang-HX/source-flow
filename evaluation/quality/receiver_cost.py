"""Fixed parser-only Java receiver workload. See receiver_cost.md."""
import argparse
import gc
import hashlib
import json
from pathlib import Path
import platform
import statistics
from time import perf_counter_ns

from jstring import Inspector

FILE = 'Drawing.java'
FACTS = ('inferred_constraints', 'receiver_constraints')
CASES = {
    'single': ('', 'Brush b = new Dot();'),
    'joined': ('boolean flag', 'Brush b; if (flag) b = new Dot(); else b = new Line();'),
    'open': ('Brush b', ''),
}
SIZES = (1, 100)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fixture(case):
    params, init = CASES[case]
    src = """class Brush { int width() { return 1; } }
class Dot extends Brush { int width() { return 2; } }
class Line extends Brush { int width() { return 4; } }
class Drawing {
"""
    spans = []
    for i in range(100):
        src += f'  int draw{i}({params}) {{ {init} int w = b.width(); return '
        spans.append((len(src), len(src) + 1))
        src += 'w; }\n'
    return src + '}\n', spans


def check(rows, spans, case, key):
    expected = [2] if case == 'single' else None
    if case == 'joined' and key == FACTS[1]:
        expected = [2, 4]
    count = 0
    for i, (row, (start, end)) in enumerate(zip(rows, spans, strict=True)):
        if (row['file'] != FILE or row['scope'] != ['Drawing', f'draw{i}']
                or row['byteOffset'] != dict(start=start, end=end)):
            raise ValueError(f'{case}/{key} wrong query at {i}')
        fact = row['facts'][key]
        if (fact['complete'] is not (expected is not None)
                or fact['unresolvedCall'] is not (expected is None)
                or fact.get('values') != expected
                or (expected is None and fact['basis'] != 'type-only')
                or (expected and fact['interval'] != dict(lower=min(expected), upper=max(expected)))):
            raise ValueError(f'{case}/{key} unexpected answer at {i}: {fact}')
        count += fact['complete']
    return count


def measure(src, spans, case, key):
    files = {FILE: src}
    gc.collect()
    t0 = perf_counter_ns()
    view = Inspector(files)
    first = view.at_many(FILE, spans, facts=key)
    t1 = perf_counter_ns()
    again = view.at_many(FILE, spans, facts=key)
    t2 = perf_counter_ns()
    if first != again:
        raise ValueError('reuse changed results')
    return dict(case=case, queries=len(spans), fact=key, cold_ns=t1-t0, reuse_ns=t2-t1,
                complete=check(first, spans, case, key), source_sha256=digest(src.encode()),
                result_sha256=digest(json.dumps(first, sort_keys=True).encode()))


def schedule(rounds, start=0):
    for r in range(start, rounds):
        for case in CASES:
            for n in SIZES:
                for key in (FACTS[::-1] if r % 2 else FACTS):
                    yield r, case, n, key


def summarize(records, rounds):
    groups = {}
    for row, (r, case, n, key) in zip(records, schedule(rounds), strict=True):
        if (row['round'], row['case'], row['queries'], row['fact']) != (r, case, n, key):
            raise ValueError('out-of-order record')
        groups.setdefault((case, n, key), []).append(row)
    summary = []
    for (case, n, key), rows in groups.items():
        if len({(x['complete'], x['source_sha256'], x['result_sha256']) for x in rows}) != 1:
            raise ValueError('inconsistent rounds')
        summary.append(dict(case=case, queries=n, fact=key, complete=rows[0]['complete'],
                            **{f'median_{mode}_ms': statistics.median(
                                x[mode+'_ns'] for x in rows) / 1e6 for mode in ('cold', 'reuse')}))
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--engine', required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--rounds', type=int, default=6)
    args = p.parse_args()
    if args.rounds < 1:
        p.error('positive rounds required')
    fixtures = {case: fixture(case) for case in CASES}
    args.out.mkdir(parents=True, exist_ok=False)
    records = []
    with (args.out / 'raw.jsonl').open('x') as out:
        for r, case, n, key in schedule(args.rounds, -1):
            src, spans = fixtures[case]
            row = measure(src, spans[:n], case, key)
            if r >= 0:
                row.update(round=r)
                records.append(row)
                print(json.dumps(row), file=out, flush=True)
    report = dict(engine=args.engine, rounds=args.rounds, python=platform.python_version(),
                  script_sha256=digest(Path(__file__).read_bytes()),
                  results=summarize(records, args.rounds))
    (args.out / 'summary.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
