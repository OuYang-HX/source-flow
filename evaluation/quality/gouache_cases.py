"""Frozen gouache classroom exercises. All snippets are inert text."""
from hashlib import sha256
import json
from pathlib import Path


_HEADERS = {
    'javascript': ('js', 'function draw(x, y) {'),
    'typescript': ('ts', 'function draw(x: boolean, y: boolean): void {'),
    'tsx': ('tsx', 'function draw(x: boolean, y: boolean): void {'),
    'arkts': ('ets', 'function draw(x: boolean, y: boolean): void {'),
    'java': ('java', 'void draw(boolean x, boolean y) {'),
    'python': ('py', 'def draw(x: bool, y: bool) -> None:'),
    'go': ('go', 'func draw(x bool, y bool) {'),
    'rust': ('rs', 'fn draw(x: bool, y: bool) {'),
    'c': ('c', 'void draw(_Bool x, _Bool y) {'),
    'cpp': ('cpp', 'void draw(bool x, bool y) {'),
}

# State changes indexed by number of canvas tones.
_MAPS = {
    2: {'ink': '11', 'wash': '00', 'flip': '10'},
    3: {'shade': '122', 'lighten': '001', 'shift': '120', 'wash': '000'},
    4: {'shade': '1233', 'lighten': '0012', 'shift': '1230', 'wash': '0000'},
}

# Palette size, initial tone, accepted tones, preceding classroom instructions,
# final choice, independently recorded tone and choice columns (00,01,10,11).
_LESSONS = (
    (2, 0, '1', 'x:ink', 'x', '0011', '0011'),
    (2, 0, '1', 'y:ink', '!y', '0101', '1010'),
    (2, 1, '0', 'x:wash', 'y', '1100', '0101'),
    (2, 0, '1', 'x:ink y:ink', 'x || y', '0111', '0111'),
    (2, 0, '1', 'x:ink y:wash', 'x && !y', '0010', '0010'),
    (2, 1, '1', '!x:wash !y:wash', 'x || y', '0001', '0111'),
    (2, 0, '1', 'x:flip y:flip', '(x && !y) || (!x && y)', '0110', '0110'),
    (2, 1, '1', 'x:flip y:flip', '!(x && y)', '1001', '1110'),
    (2, 0, '0', 'ink x:flip !y:flip', '(x && y) || (!x && !y)', '0110', '1001'),
    (2, 0, '1', 'x:ink/wash !y:flip', '!x && y', '1001', '0100'),
    (3, 0, '2', 'x:shade y:shade', 'x && y', '0112', '0001'),
    (3, 0, '12', 'x:shade y:shade', '!(!x && !y)', '0112', '0111'),
    (3, 1, '0', 'x:shift y:shift', 'x && !y', '1220', '0010'),
    (3, 2, '1', 'x:lighten y:shade', '!(x || y)', '2212', '1000'),
    (3, 1, '02', 'x:shade/lighten y:shift', '!y || x', '0120', '1011'),
    (3, 0, '1', 'shade !x:lighten y:wash', '!(y || !x)', '0010', '0010'),
    (4, 1, '23', 'x:shade y:shift', 'x && y', '1223', '0001'),
    (4, 2, '03', 'x:shift y:shift', 'x || y', '2330', '0111'),
    (4, 3, '12', 'x:lighten/wash y:shift', '!x || y', '0123', '1101'),
    (4, 0, '13', 'shift x:shade y:shade', '(x || y) && !(x && y)', '1223', '0110'),
    (2, 0, '1', 'x:return y:ink', '!x && y', '01--', '0100'),
    (3, 1, '2', '!y:return x:shade', '!x || !y', '-1-2', '1110'),
    (4, 1, '02', 'x:shift y:return shade', '!x', '2-3-', '1100'),
    (2, 1, '0', 'flip x:return !x:return', 'x || !y', '----', '1011'),
    (2, 0, '1', 'x:ink', 'ready()', None, None),
    (3, 1, '2', 'y:shade', 'x && ready()', None, None),
    (4, 2, '03', 'ready():shift', 'x || y', None, None),
    (2, 1, '0', 'x:flip', '!ready() || y', None, None),
)


def _case(lang, number, lesson):
    size, initial, accepted, steps, choice, tones, bits = lesson
    ext, header = _HEADERS[lang]
    py = lang == 'python'
    name = f'gouache_{lang}_{number:02d}'
    prefix = '# ' if py else '// '
    source = prefix + '素描课 · 明暗与选色\n' + header + '\n'
    events = []

    def offset():
        return len(source.encode('utf-8'))

    def action(symbol, depth):
        nonlocal source
        source += '    ' * depth
        start = offset()
        source += symbol if symbol == 'return' else symbol + '()'
        if symbol in _MAPS[size]:
            events.append(dict(start=start, end=offset(),
                               next=list(map(int, _MAPS[size][symbol]))))
        source += '\n' if py or lang == 'go' else ';\n'

    def branch(test, arms):
        nonlocal source
        source += '    '
        start = offset()
        if py:
            test = test.replace('!', 'not ').replace('&&', 'and').replace('||', 'or')
            source += f'if {test}:\n'
        elif lang in ('go', 'rust'):
            source += f'if {test} {{\n'
        else:
            source += f'if ({test}) {{\n'
        action(arms[0], 2)
        if len(arms) == 2:
            source += '    else:\n' if py else '    } else {\n'
            action(arms[1], 2)
        if not py:
            source += '    }\n'
        return start, offset() - 1

    for step in steps.split():
        test, sep, body = step.partition(':')
        if sep:
            branch(test, body.split('/'))
        else:
            action(test, 1)
    start, end = branch(choice, ['paint'])
    if not py:
        source += '}\n'
    contract = dict(phase='before', initial=initial, allowed=list(map(int, accepted)),
                    events=events)
    if lang == 'javascript':
        contract['booleanInputs'] = True
    rows = None if tones is None else [
        None if tone == '-' else dict(state=int(tone), condition=bit == '1')
        for tone, bit in zip(tones, bits, strict=True)
    ]
    return dict(id=name, language=lang, file=f'{name}.{ext}', source=source,
                start=start, end=end, group='protection' if rows is None else 'regular',
                contract=contract, rows=rows)


def frozen():
    return [_case(lang, i, lesson) for lang in _HEADERS
            for i, lesson in enumerate(_LESSONS, 1)]


def _digest(data):
    return sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':')).encode('utf-8')).hexdigest()


def registration():
    cases = frozen()
    inputs = [{k: v for k, v in c.items() if k != 'rows'} for c in cases]
    truth = [dict(id=c['id'], rows=c['rows']) for c in cases]
    counts = {group: sum(c['group'] == group for c in cases)
              for group in ('regular', 'protection')}
    return dict(generator_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                inputs_sha256=_digest(inputs), truth_sha256=_digest(truth),
                total=len(cases), counts=counts)
