"""Offline extraction only. Run with the directory containing test/ as argument."""
import hashlib
import json
from pathlib import Path
import re
import sys
from collections import Counter

ROOT = Path(__file__).resolve().parent / 'results/sqlite_lessons'
HEAD = re.compile(rb'(?m)^[ \t]*do_execsql_test\b')
DIRECT = re.compile(rb'(?m)[ \t]*do_execsql_test[ \t]+([\w.-]+)[ \t]+\{([^{}]*)\}[ \t]+\{(\{\}|[^{}]*)\}[ \t]*$')
TOKEN = re.compile(rb'\d+|[A-Z_][A-Z_0-9]*|<<|>>|<=|>=|<>|!=|==|[()+*/%=~<>&|,-]')
FORBIDDEN = re.compile(rb'--|/\*|\|\||->|[\x00-\x08\x0b-\x1f]', re.ASCII)
PREC = {word: i for i, group in enumerate((
    'OR','AND','IS IN BETWEEN == = != <>','< > <= >=','& | << >>','+ -','* / %'
), 1) for word in group.split()}
ARITY = {'COALESCE': (2, None), 'IFNULL': (2,2), 'NULLIF': (2,2), 'IIF': (2,None)}


class Skip(ValueError):
    pass


def digest(b):
    return hashlib.sha256(b).hexdigest()


class Parser:
    """Recognize syntax without computing any expression."""
    def __init__(self, body):
        if FORBIDDEN.search(body.replace(b'\r', b' ').replace(b'\n', b' ')):
            raise Skip('forbidden')
        self.words = []
        p = 0
        body = body.upper()
        while p < len(body):
            if body[p] in b' \n\t\r':
                p += 1
                continue
            m = TOKEN.match(body, p)
            if not m:
                raise Skip('outside_lexicon')
            if m[0].isdigit() and re.match(rb'[A-Z_]', body[m.end():]):
                raise Skip('outside_lexicon')
            self.words.append(m[0].decode())
            p = m.end()
        self.words.reverse()

    def peek(self):
        return self.words[-1] if self.words else ''

    def take(self, s):
        if self.peek() == s:
            self.words.pop()
            return True
        return False

    def need(self, s):
        if not self.take(s):
            raise Skip('grammar')

    def args(self):
        self.need('(')
        n = 1
        self.expr()
        while self.take(','):
            self.expr()
            n += 1
        self.need(')')
        return n

    def expr(self, minimum=1):
        if not self.words:
            raise Skip('grammar')
        w = self.words.pop()
        if w in ('+', '-', '~', 'NOT'):
            self.expr(3 if w == 'NOT' else 8)
        elif w == '(':
            self.expr()
            self.need(')')
        elif w in ARITY:
            lo, hi = ARITY[w]
            n = self.args()
            if n < lo or (hi and n > hi):
                raise Skip('arity')
        elif w == 'CASE':
            if self.peek() != 'WHEN':
                self.expr()
            self.need('WHEN')
            while True:
                self.expr()
                self.need('THEN')
                self.expr()
                if not self.take('WHEN'):
                    break
            if self.take('ELSE'):
                self.expr()
            self.need('END')
        elif not w.isdecimal() and w not in ('NULL','TRUE','FALSE'):
            raise Skip('outside_grammar')
        while self.words:
            if minimum <= 3 and self.take('NOT'):
                if self.peek() not in ('IN','BETWEEN'):
                    raise Skip('grammar')
            level = PREC.get(self.peek(), 0)
            if level < minimum:
                return
            op = self.words.pop()
            if op == 'IN':
                self.args()
                continue
            if op == 'IS':
                self.take('NOT')
            self.expr(level+1)
            if op == 'BETWEEN':
                self.need('AND')
                self.expr(level+1)


def locate(sql):
    m = re.match(rb'[ \t\n\r]*SELECT[ \t\n\r]+', sql, re.I)
    if not m:
        raise Skip('not_direct_select')
    body = sql[m.end():].rstrip(b' \r\t\n').removesuffix(b';').rstrip(b' \r\t\n')
    if b';' in body:
        raise Skip('extra_semicolon')
    parser = Parser(body)
    parser.expr()
    if parser.words:
        raise Skip('multiple_columns' if parser.peek() == ',' else 'trailing')
    return m.end(), m.end()+len(body)


def label(inner):
    # Tcl outer braces have already been removed. Empty list has zero rows.
    s = inner.strip()
    if not s:
        raise Skip('zero_results')
    if s == b'{}':
        # One empty cell. String literals and text-producing operators excluded.
        return None
    if not re.fullmatch(rb'-?(0|[1-9][0-9]*)', s):
        raise Skip('ambiguous_label')
    return int(s)


def encode(x):
    return (json.dumps(x, sort_keys=True, separators=(',', ':')) + '\n').encode()


def build(data):
    lock = (ROOT/'sources.json').read_bytes()
    manifest = json.loads(lock)
    counts = {'pilot': Counter(), 'extension': Counter()}
    inputs, labels, exclusions = [], [], []
    for name, expected in sorted(manifest['files'].items()):
        if expected is None:
            continue
        b = (data/name).read_bytes()
        if digest(b) != expected:
            raise ValueError('source hash mismatch: '+name)
        count = counts['pilot' if name in manifest['pilot'] else 'extension']
        for head in HEAD.finditer(b):
            pos = head.start()
            key = f'{name}@{pos}'
            try:
                m = DIRECT.match(b, pos)
                if not m:
                    raise Skip('not_direct_braces')
                sql = m[2]
                start, end = locate(sql)
                value = label(m[3])
                # Only default NULL rendering before any configuration is proven here.
                if value is None and re.search(rb'(?im)^\s*db\s+nullvalue\b', b[:pos]):
                    raise Skip('ambiguous_null_mode')
            except Skip as exc:
                count[str(exc)] += 1
                exclusions.append(dict(id=key, reason=str(exc)))
                continue
            h = digest(sql)
            split = 'holdout' if int(h,16)%5 == 0 else 'train'
            count[split] += 1
            inputs.append(dict(id=key, sql=sql.decode(), start=start, end=end,
                               sha256=h, split=split, source_start=m.start(2)))
            labels.append(dict(id=key, value=value))
    outputs = {k:b''.join(map(encode, rows)) for k,rows in
               [('inputs',inputs), ('labels',labels), ('exclusions',exclusions)]}
    registration = dict(commit=manifest['commit'], counts=counts, total=len(inputs),
                        raw_query='bytes inside Tcl braces including whitespace and terminal semicolon',
                        offsets='UTF-8 [start,end) relative to sql; source_start relative to file',
                        grouping='int(sha256(raw_query),16)%5 == 0 is holdout',
                        population='line-leading do_execsql_test; first exclusion reason',
                        files=manifest['files'], sources_sha256=digest(lock), reader_sha256=digest(Path(__file__).read_bytes()),
                        sha256={k+'.jsonl':digest(v) for k,v in outputs.items()})
    reg = ROOT/'registration.json'
    if reg.exists() and json.loads(reg.read_bytes()) != registration:
        raise ValueError('registration mismatch')
    for k,v in outputs.items():
        (data/(k+'.jsonl')).write_bytes(v)
    return registration


if __name__ == '__main__':
    print(encode(build(Path(sys.argv[1]))).decode(), end='')
