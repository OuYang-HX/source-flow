"""Frozen classroom palette fixtures. No subject source is evaluated."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import traceback

REGISTER = Path(__file__).resolve().parent / 'results/transfer_cases/registration.json'
LANGS = dict(Java='java', JS='js', TS='ts', TSX='tsx', ArkTS='ets',
             Python='py', Go='go', C='c', **{'C++':'cpp', 'Rust':'rs'})


def designs():
    # Each route explicitly lists call markers from leaf to root, then its origin.
    yield 'brush', [], ['<a>dab(paint)</a>'], 'all-copies', ['a:E']
    yield 'paper', [], ['<a>dab(sheet)</a>'], 'no-copy', ['a:O']
    yield 'chalk', [], ['<a>dab(<L>17</L>)</a>'], 'no-copy', ['a:L']
    yield 'wash', [], ['+cup=(paint)', '+well=cup', '<a>dab((well))</a>'], 'all-copies', ['a:E']
    yield 'tray', [('pour', 'left right', ['<b>dab(right)</b>'])], [
        '<a>pour(sheet, paint)</a>'], 'all-copies', ['ba:E']
    yield 'frame', [('rim', 'ink border', ['+cup=ink', '<b>dab(cup)</b>'])], [
        '<a>rim(sheet, paint)</a>'], 'no-copy', ['ba:O']
    yield 'mural', [('coat', 'edge shade', ['<c>dab(shade)</c>']),
                    ('mix', 'tone base', ['+jar=tone', '<b>coat(base, jar)</b>'])], [
        '<a>mix(paint, sheet)</a>'], 'all-copies', ['cba:E']
    yield 'stamp', [('press', 'hue', ['<b>dab(<L>23</L>)</b>'])], [
        '<a>press(paint)</a>', '<d>press(sheet)</d>'], 'no-copy', ['ba:L', 'bd:L']
    yield 'sky', [], ['+pot=paint', '<a>dab(pot)</a>', '<b>dab(paint)</b>'], 'all-copies', ['a:E', 'b:E']
    yield 'wall', [], ['<a>dab(sheet)</a>', '<b>dab(<L>31</L>)</b>'], 'no-copy', ['a:O', 'b:L']
    yield 'leaf', [('draw', 'tone', ['<b>dab(tone)</b>'])], [
        '<a>draw(paint)</a>', '<c>draw(sheet)</c>'], 'mixed', ['ba:E', 'bc:O']
    yield 'flower', [('petal', 'hue seed', ['<b>dab(hue)</b>', '<c>dab(seed)</c>'])], [
        '<a>petal(paint, <L>7</L>)</a>'], 'mixed', ['ba:E', 'ca:L']
    yield 'blend', [], ['<a>dab(paint + sheet)</a>'], 'unknown', []
    yield 'glaze', [], ['<a>dab(paint)</a>', '<b>dab(sheet + 2)</b>'], 'unknown', []
    yield 'spiral', [('curl', 'hue', ['<b>dab(hue)</b>', '<c>curl(hue)</c>'])], [
        '<a>curl(paint)</a>'], 'unknown', []
    yield 'repaint', [], ['!cup=paint', 'cup = sheet', '<a>dab(cup)</a>'], 'no-copy', ['a:O']


def render(lang, helpers, body, reverse):
    def param(name):
        if lang in ('TS','TSX','ArkTS'):
            return name + ': number'
        if lang == 'Rust':
            return name + ': i32'
        if lang == 'Go':
            return name + ' int'
        if lang == 'Python':
            return name + ': int'
        if lang == 'JS':
            return name
        return 'int ' + name

    def stmt(s):
        if s.startswith('<c>curl'):
            if lang == 'Python':
                return 'if hue > 0:\n        '+s
            if lang in ('Rust', 'Go'):
                return 'if hue > 0 { '+s+'; }'
            return 'if (hue > 0) { '+s+'; }'
        if s[0] in '+!':
            name, value = s[1:].split('=')
            s = dict(Python='', Go='', JS='let ', TS='let ', TSX='let ',
                     ArkTS='let ', Rust='let mut ' if s[0]=='!' else 'let ').get(lang,'int ')
            s += name + (' := ' if lang=='Go' else ' = ') + value
        return s + ('' if lang in ('Python','Go') else ';')

    lines = [('#' if lang=='Python' else '//') + ' 课堂绘画']
    if lang=='Go':
        lines.append('package palette')
    if lang=='Java':
        lines.append('class Palette {')
    for name, args, statements in [('dab','<Q>color</Q>',[]), *helpers,
                                   ('lesson','<O>sheet</O> <E>paint</E>' if reverse else '<E>paint</E> <O>sheet</O>',body)]:
        prefix = dict(Java='static void', Python='def', Go='func', Rust='fn',
                      TS='function', TSX='function', JS='function', ArkTS='function').get(lang,'void')
        suffix = dict(Python=' -> None:', TS=': void {', TSX=': void {',
                      ArkTS=': void {').get(lang,' {')
        lines.append(prefix+' '+name+'('+', '.join(map(param,args.split()))+')'+suffix)
        lines.extend('    '+stmt(s) for s in statements)
        if lang!='Python':
            lines.append('}')
        elif not statements:
            lines.append('    pass')
    if lang=='Java':
        lines.append('}')
    return '\n'.join(lines)+'\n'


def fixtures():
    for lang, ext in LANGS.items():
        for name, helpers, body, verdict, routes in designs():
            file = 'Palette.'+ext
            marked = render(lang, helpers, body, len(name)%2)
            source, pos = '', {}
            for token in re.split(r'(</?[A-Za-z]>)', marked):
                if token.startswith('<'):
                    label = token[-2]
                    offset = len(source.encode())
                    if token.startswith('</'):
                        pos[label]['byteOffset']['end'] = offset
                    else:
                        assert label not in pos
                        pos[label] = dict(file=file, line=1+source.count('\n'),
                                          byteOffset=dict(start=offset))
                else:
                    source += token
            expected = []
            for route in routes:
                calls, key = route.split(':')
                expected.append(dict(calls=[pos[k] for k in calls], origin=pos[key],
                                     relation=dict(E='entry', O='other', L='literal')[key]))
            yield dict(id=lang+'/'+name, language=lang, source=source, file=file,
                       group='guard' if verdict=='unknown' or name=='repaint' else 'score',
                       receiver=pos['Q'], entry=pos['E'], comparison=verdict, routes=expected)


def frozen():
    data = REGISTER.read_bytes()
    return sha256(data).hexdigest(), json.loads(data)


def collect(Inspector, Request, path):
    digest, cases = frozen()
    rows = {}
    for c in cases:
        try:
            view = Inspector({c['file']:c['source']})
            q = c['receiver']['byteOffset']
            e = c['entry']['byteOffset']
            req = Request(c['file'], q['start'], q['end'], 'input_transfer',
                          {'entry':dict(file=c['file'], **e)})
            raw = view.decide(req).to_dict()
            json.dumps(raw, allow_nan=False)
            rows[c['id']] = {'raw':raw}
        except Exception:
            rows[c['id']] = {'exception':traceback.format_exc()}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf8') as out:
        json.dump(dict(registration=digest, rows=rows), out, ensure_ascii=False)
    return path


def point(p):
    b = p['byteOffset']
    nums = (p['line'], b['start'], b['end'])
    if not all(type(n) is int for n in nums):
        raise ValueError()
    return (p['file'], *nums)


def signature(r):
    return (r['relation'], tuple(map(point, r['calls'])), point(r['origin']))


def classify(c, row):
    if 'exception' in row:
        return 'exception'
    try:
        f = row['raw']['answer']['facts']['input_transfer']
        if f['kind'] != 'input-transfer' or not all(isinstance(f[k],list)
                for k in ('reasons','routes','assumptions')):
            return 'invalid'
        if f['complete'] is False and f['comparison']=='unknown':
            return 'unresolved' if f['reasons'] else 'invalid'
        if f['complete'] is not True or f['comparison']=='unknown':
            return 'invalid'
        if f['comparison'] != c['comparison'] or f['reasons']:
            return 'wrong_definite'
        if Counter(r['relation'] for r in f['routes']) != Counter(
                r['relation'] for r in c['routes']):
            return 'wrong_definite'
    except (KeyError, TypeError):
        return 'invalid'
    try:
        if Counter(map(signature,f['routes'])) == Counter(map(signature,c['routes'])):
            return 'correct'
    except (KeyError, TypeError, ValueError):
        pass
    return 'location_error'


def score(path):
    digest, cases = frozen()
    record = json.loads(Path(path).read_bytes())
    rows = record['rows']
    if record['registration'] != digest or set(rows) != {c['id'] for c in cases}:
        raise ValueError('registration or case set mismatch')
    counts, outcomes, diagnostics = {}, {}, {}
    for c in cases:
        status = classify(c, rows[c['id']])
        outcomes[c['id']] = status
        raw = rows[c['id']].get('raw')
        if isinstance(raw, dict) and raw.get('answer') is None:
            diagnostics[c['id']] = {k:raw.get(k) for k in ('reason','diagnostics')}
        for lang in ('total', c['language']):
            group = counts.setdefault(lang, {}).setdefault(c['group'], Counter(
                dict.fromkeys(('exception','invalid','wrong_definite','location_error',
                               'correct','unresolved','passed','n'),0)))
            group['n'] += 1
            group[status] += 1
            group['passed'] += int(status=='correct' or
                                   (c['group']=='guard' and status=='unresolved'))
    return dict(registration=digest, counts=counts, outcomes=outcomes, diagnostics=diagnostics,
                success=all(v['n']==v['passed'] for v in counts['total'].values()))
