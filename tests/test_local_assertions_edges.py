"""Static selection only. Classroom snippets are inert UTF-8 bytes."""
import unittest

from jstring.inspection import Inspector, Request

FACT = 'local_assertions'


def query(source, selected, name='Paint.java'):
    code = source.encode()
    start = code.rindex(selected.encode())
    return Inspector({name: code}), Request(name, start, start + len(selected.encode()), FACT)


def paint(body, selected, params='boolean red'):
    return query('class Paint { void draw(' + params + ') { ' + body + ' } }', selected)


def analyse(pair):
    view, request = pair
    return view.decide(request)


def drawing(body, selected):
    return query('def draw(red):\n    ' + body, selected, 'draw.py')


class DrawingChecks(unittest.TestCase):
    def status(self, pair, expected):
        d = analyse(pair)
        self.assertEqual(d.reason.value, expected, d.diagnostics)
        result = d.answer['facts'][FACT]
        self.assertEqual(result['complete'], expected == 'solved')
        if not result['complete']:
            for mode in ('enabled', 'disabled'):
                self.assertEqual(result[mode]['rows'], {})
        return result

    def test_lines(self):
        for sep in ('\n', '\r\n', '\r'):
            with self.subTest(sep=sep):
                pair = drawing('# color' + sep + '    red = not red\n    assert red', 'assert red')
                # Python treats CR as a physical newline. Abstaining is safe.
                if sep == '\r' and analyse(pair).reason.value in ('unsupported', 'invalid_source'):
                    continue
                f = self.status(pair, 'solved')
                self.assertEqual(f['enabled']['rows']['passed'], [0])

    def test_python_forms(self):
        for s in ('assert (not red), "blue"', 'assert not red == True'):
            f = self.status(drawing(s, s), 'solved')
            self.assertEqual(f['enabled']['rows']['passed'], [0])
        for s in ('assert (red, "blue")', 'assert True or (red := False)'):
            self.status(drawing(s, s), 'unsupported')

    def test_python_modes(self):
        f = self.status(drawing('assert red; red = not red; assert red', 'assert red'), 'solved')
        self.assertEqual(f['enabled']['rows']['earlierStop'], [0])
        self.assertEqual(f['enabled']['rows']['stopped'], [1])
        self.assertEqual(f['disabled']['rows']['skipped'], [0, 1])

    def test_declarations(self):
        self.status(query('class Paint { boolean red; void draw(){ assert red; }}',
                          'assert red;'), 'unsupported')
        f = self.status(paint('{boolean blue=red;} {boolean blue=!red; assert blue;}',
                              'assert blue;'), 'solved')
        self.assertEqual(f['enabled']['rows']['passed'], [0])

    def test_integer(self):
        s = 'assert radius/2==-2 && radius%2==-1;'
        f = self.status(paint('int radius=-5; ' + s, s), 'solved')
        self.assertEqual(f['enabled']['rows']['passed'], [0, 1])
        for s in ('assert 2147483647+1<0;', 'assert 1/0==2;'):
            self.status(paint(s, s), 'unsupported')

    def test_length(self):
        s = 'assert color.length()==2 && !color.isEmpty();'
        f = self.status(paint('String color="🎨"; ' + s, s), 'solved')
        self.assertEqual(f['enabled']['rows']['passed'], [0, 1])

    def test_skipped_call_policy(self):
        # _validate promises to reject side effects even on skipped arms.
        s = 'assert true || blue();'
        source = 'class Paint { int color; boolean blue(){color++; return true;} void draw(){'+s+'} }'
        self.status(query(source, s), 'unsupported')

    def test_repeated_selection(self):
        source = 'class Paint { void draw(boolean red){assert red;} void fill(boolean red){assert !red;} }'
        view, a = query(source, 'assert red;')
        _, b = query(source, 'assert !red;')
        for req, passed in ((a, [1]), (b, [0]), (a, [1])):
            f = self.status((view, req), 'solved')
            self.assertEqual(f['enabled']['rows']['passed'], passed)
            f['enabled']['rows']['passed'].clear()

    def test_return(self):
        for pair in (paint('if(red) return; assert red;', 'assert red;'),
                     drawing('if red: return\n    assert red', 'assert red')):
            f = self.status(pair, 'solved')
            for mode in ('enabled', 'disabled'):
                self.assertEqual(f[mode]['rows']['returned'], [1])
            self.assertEqual(f['disabled']['rows']['skipped'], [0])

    def test_parameter_budget(self):
        for n in (9, 65):
            with self.subTest(n=n):
                params = ','.join('boolean c'+str(i) for i in range(n))
                self.status(paint('assert true;', 'assert true;', params), 'exhausted')

    def test_depth_budget(self):
        for n in (32, 33):
            j = 'assert ' + '!'*n + 'red;'
            p = 'assert ' + 'not '*n + 'red'
            for pair in (paint(j, j), drawing(p, p)):
                with self.subTest(depth=n, name=pair[1].file):
                    self.status(pair, 'solved' if n == 32 else 'exhausted')
