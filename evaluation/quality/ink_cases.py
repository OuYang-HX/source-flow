"""Independent finite classroom examples. No Java runtime or parser required."""

import hashlib
import json
from pathlib import Path

LOW = -(1 << 31)
HIGH = (1 << 31) - 1
MASK = (1 << 32) - 1


def signed(value):
    return ((value - LOW) & MASK) + LOW


def quotient(x, y):
    magnitude = abs(x) // abs(y)
    return -magnitude if (x < 0) != (y < 0) else magnitude


OPS = (
    ('divide', '/', quotient),
    ('remainder', '%', lambda x, y: x - quotient(x, y) * y),
    ('left', '<<', lambda x, y: x << (y & 31)),
    ('right', '>>', lambda x, y: x >> (y & 31)),
    ('unsigned', '>>>', lambda x, y: (x & MASK) >> (y & 31)),
    ('and', '&', lambda x, y: x & y),
    ('or', '|', lambda x, y: x | y),
    ('xor', '^', lambda x, y: x ^ y),
    ('add', '+', lambda x, y: x + y),
    ('subtract', '-', lambda x, y: x - y),
    ('multiply', '*', lambda x, y: x * y),
    ('invert', '+', lambda x, y: (~x) + y),
)
PAIRS = (
    (LOW, -1), (HIGH, 1), (-17, 5), (17, -5),
    (-1, 32), (0, -33), (LOW, 31), (HIGH, -31),
    (65536, 65536), (-23, -4), (LOW + 1, 2), (-2, 33),
    (1, LOW), (0x55555555, HIGH), (-31, 3), (42, -7),
)
COMPARE = (
    ('==', lambda x, y: x == y), ('!=', lambda x, y: x != y),
    ('>', lambda x, y: x > y), ('<=', lambda x, y: x <= y),
    ('<', lambda x, y: x < y), ('>=', lambda x, y: x >= y),
)


def exercise(op, row):
    name, token, fn = OPS[op]
    x, y = PAIRS[row]
    mode = (row + op) % 8
    arity = (row // 2 + op) % 4
    params = ', '.join('boolean ' + ch for ch in 'abc'[:arity])
    a, b, c = list('abc'[:arity]) + ['true', 'false', 'true'][arity:]
    left = '(~pixel)' if name == 'invert' else 'pixel'
    expression = f'({left} {token} STEP)'
    members = f'    static final int STEP = {y};\n'
    if row % 3 == 1:
        members += f'    static int mix(int pixel) {{ return {expression}; }}\n'
        expression = 'mix(pixel)'
    cmp_token, compare = COMPARE[(row + 3 * op) % len(COMPARE)]
    pivot = (0, -1, 1, LOW, HIGH, x, y, 7)[(row + 5 * op) % 8]
    test = f'(shade {cmp_token} ({pivot}))'
    logic = (row + op // 2) % 6
    condition = (
        test, f'({test} ^ {b})', f'({test} & ({a} | {c}))',
        f'({test} | ({a} ^ {c}))',
        f'({test} && (pixel != 0 && 12 / pixel >= 0))',
        f'({test} || (pixel == 0 || 9 % pixel != 0))',
    )[logic]
    target = f'assert {condition};'
    prefix, suffix = (
        ('', ''),
        (f'if (!{a}) return;\n', ''),
        (f'if ({b} ^ {a}) {{\n', '\n}'),
        (f'assert {a} | {b};\n', ''),
        ('for (int i = 0; i < 4; i++) {\n', '\n}'),
        (f'int i = 0;\nwhile (i < 3) {{\ni++;\nif (i == 2 && {a}) continue;\n', '\n}'),
        ('int i = 0;\ndo {\n', '\ni++;\n} while (i < 5);'),
        (f'for (int i = 0; i < 3; i++) {{\nassert i != 1 || {b};\n', '\n}'),
    )[mode]
    offset = 'i' if mode >= 4 else '0'
    body = (prefix + f'int pixel = ({a} ? ({x}) : ({y})) + {offset};\n'
            + f'int shade = {expression};\n' + target + suffix)

    def observe(mask, enabled):
        p, q, r = [bool(mask & (1 << j)) if j < arity else fallback
                   for j, fallback in enumerate((True, False, True))]
        if mode == 1 and not p:
            return ['returned', 0, False]
        if mode == 2 and p == q:
            return ['bypassed', 0, False]
        if mode == 3 and enabled and not (p or q):
            return ['earlierStop', 0, False]
        indices = {4: range(4), 5: (1, 3) if p else (1, 2, 3),
                   6: range(5), 7: range(3)}.get(mode, (0,))
        if not enabled:
            return ['skipped', len(indices), False]
        visits = 0
        for t in indices:
            if mode == 7 and t == 1 and not q:
                break
            visits += 1
            v = signed((x if p else y) + t)
            ok = compare(signed(fn(v, y)), pivot)
            passed = (
                ok, ok != q, ok and (p or r), ok or (p != r),
                ok and v != 0 and quotient(12, v) >= 0,
                ok or v == 0 or 9 - quotient(9, v) * v != 0,
            )[logic]
            if not passed:
                return ['stopped' if visits == 1 else 'passed', visits, True]
        return ['passed', visits, False]

    truth = {key: [observe(mask, enabled) for mask in range(1 << arity)]
             for key, enabled in [('enabled', True), ('disabled', False)]}
    return name, params, members, body, target, truth


def package(number, record):
    family, params, members, body, target, truth = record
    cls = f'Ink{number:03d}'
    lines = []
    indent = 2
    for line in body.splitlines():
        indent -= int(line.startswith('}'))
        lines.append('    ' * indent + line)
        indent += int(line.endswith('{'))
    source = (f'class {cls} {{\n{members}    void draw({params}) {{\n'
              + '\n'.join(lines) + '\n    }\n}\n')
    data = source.encode()
    start = data.index(target.encode())
    return dict(id=cls.lower(), language='java', file=cls + '.java',
                source=source, start=start, end=start + len(target.encode()),
                family='ink_' + family,
                group='regular' if truth is not None else 'protection', truth=truth)


def frozen():
    records = [exercise(i, j) for i in range(len(OPS)) for j in range(len(PAIRS))]
    for family, members, expr in (
        ('state', '    int origin;\n', 'origin >= 0'),
        ('state', '    static int scale;\n', 'scale < 50'),
        ('effect', '    int width;\n', '++width > 0'),
        ('effect', '    static int color;\n', '(color = 3) == 3'),
        ('zero', '', '12 / gap == 3'),
        ('zero', '', '7 % gap != 1'),
    ):
        target = f'assert {expr};'
        body = ('int gap = 0;\n' if family == 'zero' else '') + target
        records.append((family, '', members, body, target, None))
    return [package(i, rec) for i, rec in enumerate(records, 1)]


def registration():
    cases = frozen()

    def digest(items):
        raw = json.dumps(items, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
        return hashlib.sha256(raw.encode()).hexdigest()

    return dict(generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                inputs_sha256=digest([{k: v for k, v in c.items() if k != 'truth'}
                                      for c in cases]),
                labels_sha256=digest([dict(id=c['id'], truth=c['truth']) for c in cases]))
