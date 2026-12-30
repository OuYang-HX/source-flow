"""Deterministic Java drawing predicates. No Java runtime or parser required."""
import hashlib
import json


def digest(rows):
    data = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256((data + '\n').encode()).hexdigest()


def signed(value):
    return (value + 2**31) % 2**32 - 2**31


def predicate(slot, n, bit):
    # Derive numeric witnesses directly in Z, reducing at Java int boundaries.
    k = n % 29 + 2
    x = 2147483647 - n
    ink = ('蓝', '🌈', '橙🎨', '🖌️')[n % 4]
    width = len(ink.encode('utf-16-le')) // 2
    p = str(n % 3 == 0).lower()
    q = str(n % 3 != 0).lower()
    choices = [
        (f'({x} + {n + k})', signed(x + n + k)),
        (f'(-2147483648 - {n})', signed(-2**31 - n)),
        (f'({x} * {k})', signed(x * k)),
        (f'(-{n} >>> -{k})', (2**32 - n) // 2**(32-k)),
        (f'(-{n} >> {k+32})', -n // 2**k),
        (f'({n} << -{k})', signed(n * 2**(32-k))),
        (f'(~{n} ^ ({k} | 128))', (-n-1) ^ (k | 128)),
        (f'(-{n} % {k})', -(n % k)),
        (f'(-{n} / {k})', -(n // k)),
        ('(-2147483648 / -1)', -2**31),
        (f'"{ink}".length()', width),
        (f'("{ink}" + {n} + {k}).length()', width + len(str(n)) + len(str(k))),
        (f'({n} + {k} + "{ink}").length()', width + len(str(n+k))),
        (f'({p} ? {k} : -{n})', k if n % 3 == 0 else -n),
        (f'(({n} & 15) + ({k} << 3))', n % 16 + 8*k),
        (f'(-(-2147483648) + {n})', n-2**31),
    ]
    lhs, value = choices[slot]
    op = ('==', '!=', '<', '>=', '>', '<=')[n % 6]
    delta = { '==': int(not bit), '!=': int(bit), '<': int(bit),
              '>=': int(not bit), '>': -int(bit), '<=': -int(not bit)}[op]
    if value + delta < -2**31 or value + delta >= 2**31:
        op, delta = '==', int(not bit) * (1 if value < 0 else -1)
    test = f'{lhs} {op} {value + delta}'
    return (
        test,
        f'({test}) && ({p} || {q})',
        f'("{ink}".isEmpty() || ({test}))',
        f'({p} && {q}) || ({test})',
        f'!(({test}) ^ "".isEmpty())',
        f'({p} != {q}) ? ({test}) : {p}',
        f'({test}) == !"{ink}".isEmpty()',
        f'({test}) | ({p} & {q})',
    )[(n // 7) % 8]


def drawing(index, family, split, group, target, expected):
    name = f'Palette{index:03}'
    before, after = {
        'expression': ('return ', ';'),
        'guard': ('if (', ') { return true; }\n        return false;'),
        'assertion': ('assert ', ' : "stroke";\n        return visible;'),
    }[family]
    pre = (f'class {name} {{\n'
           '    int shade;\n'
           '    boolean draw(int radius, boolean visible) {\n'
           '        // 色板 🎨\n'
           '        int size = radius;\n'
           '        if (size < 0) { size = 0; }\n'
           '        ' + before)
    return dict(id=name, file=name+'.java', language='java',
                source=pre+target+after+'\n    }\n}\n',
                start=len(pre.encode()), end=len((pre+target).encode()),
                family=family, split=split, group=group, expected=expected)


def frozen() -> list[dict]:
    rows = []
    for f, family in enumerate(('expression', 'guard', 'assertion')):
        for s, split in enumerate(('calibration', 'holdout')):
            block = 2*f+s
            order = sorted(range(16), key=lambda i: digest([block, i]))
            for slot in range(16):
                index = block*20+slot
                bit = order.index(slot) < 8
                n = 31 + 37*index + block
                target = predicate(slot, n, bit)
                rows.append(drawing(index, family, split, 'regular', target,
                                    'always-true' if bit else 'always-false'))
            for j, target in enumerate((
                f'visible ^ (radius < {block})',
                f'shade != {block}',
                f'Math.abs(radius) > {block}',
                f'((long) radius << 34) <= {block}L',
            )):
                rows.append(drawing(block*20+16+j, family, split, 'protection',
                                    target, 'unknown'))
    return rows


def registration():
    rows = frozen()
    inputs = [{k:v for k,v in row.items() if k != 'expected'} for row in rows]
    labels = [dict(id=row['id'], expected=row['expected']) for row in rows]
    return dict(count=len(rows), inputs_sha256=digest(inputs), labels_sha256=digest(labels))
