"""Palette visibility predicates. Offline oracle uses algebraic annotations only."""
from itertools import product
from pathlib import Path
import json

OUT = Path(__file__).resolve().parents[2]/'results'/'boolean_variants'
KEYS = ('false','true','null')


def oracle(inputs, rule):
    # All conjuncts are independent switches. Only the first may be unknown.
    # A false switch dominates unknown. Complement pairs preserve unknown.
    counts = dict.fromkeys(KEYS, 0)
    witnesses = dict.fromkeys(KEYS)
    for row in product(*[(False, True, None) if x['nullable'] else (False, True)
                         for x in inputs]):
        unknown = None in row and False not in row
        if rule == 'null' or unknown:
            key = 'null'
        elif rule == 'all':
            key = KEYS[int(all(row))]
        else:
            key = rule
        counts[key] += 1
        if witnesses[key] is None:
            witnesses[key] = list(row)
    possible = [k for k in KEYS if counts[k]]
    # Each axis can toggle conjunction with peers true, or toggle whether
    # the complementary pair is unknown with the nullable switch unknown.
    active = rule == 'all' or (counts['null'] and len(possible)>1)
    return dict(verdict='mixed' if len(possible)>1 else 'always-'+possible[0],
                counts=counts, witnesses=witnesses,
                essential=list(range(len(inputs))) if active else [])


def cases():
    for lang in ('go','sql'):
        sql = lang == 'sql'
        neg, conj, disj = ('NOT ', ' AND ', ' OR ') if sql else ('!', ' && ', ' || ')

        def make(expr, inputs, alt, rule, label, broken=False):
            args = ', '.join(dict.fromkeys(x['name'] for x in inputs)) or 'a'
            if sql:
                left, right = ('SELECT color FROM palette WHERE ', ';') if alt else (
                    'SELECT ', ' FROM palette;')
            else:
                base = 'package canvas'
                fn = f'func Visible({args} bool) bool {{'
                left, right = ((base+'; '+fn+' if ', ' { return true }; return false }\n')
                               if alt else (base+'\n\n'+fn+'\n    return ', '\n}\n'))
            return dict(id=lang+'-'+label, file='canvas.'+lang, src=left+expr+right,
                        start=len(left), end=len(left)+len(expr), inputs=inputs,
                        expected=oracle(inputs, rule) if rule else None, broken=broken)

        for n in (1,3,8,16):
            names = list('abcdefghijklmnop'[:n])
            inputs = [dict(name=x, nullable=False) for x in names]

            def balance(xs):
                if len(xs)==1:
                    return xs[0]
                k = len(xs)//2
                return '('+balance(xs[:k])+conj+balance(xs[k:])+')'

            for shape, core in [('flat','('+conj.join(names)+')'),
                                ('balanced','(('+balance(names)+'))')]:
                for alt in (0,1):
                    for rule, expr in [('all',core), ('true',core+disj+neg+core),
                                       ('false',core+conj+neg+core)]:
                        label = f'{n}-{shape}-{alt}-{rule}'
                        yield make(expr,inputs,alt,rule,label)
                        if sql and n in (1,3):
                            nullable = [dict(x,nullable=i==0) for i,x in enumerate(inputs)]
                            yield make(expr,nullable,alt,rule,label+'-nullable')
        one = [dict(name='a',nullable=False)]
        if sql:
            for alt in (0,1):
                yield make('NULL AND (a OR NOT a)',one,alt,'null',f'null-{alt}')
        yield make('a'+conj+'b',one,0,None,'undeclared')
        yield make('a'+disj,one,1,None,'dangling',True)
        yield make('(a',one,0,None,'unclosed',True)
        yield make('a',one*2,0,None,'duplicate')


def syntax(case):
    import tree_sitter as ts, tree_sitter_go, tree_sitter_sql
    grammar = tree_sitter_go if case['file'].endswith('.go') else tree_sitter_sql
    root = ts.Parser(ts.Language(grammar.language())).parse(case['src'].encode()).root_node
    return not root.has_error


def score(case, normalized):
    if case['expected'] is None:
        return normalized.get('rejected') is True
    return (normalized.get('evidence') == [case['file'],case['start'],case['end']]
            and all(json.dumps(normalized.get(k),sort_keys=True)==json.dumps(v,sort_keys=True)
                    for k,v in case['expected'].items()))


if __name__ == '__main__':
    rows = list(cases())
    for c in rows:
        c['syntax_ok'] = syntax(c)
        assert c['syntax_ok'] != c['broken'], c['id']
    (OUT/'cases.json').write_text(json.dumps(rows,indent=2)+'\n')
    print(len(rows))
