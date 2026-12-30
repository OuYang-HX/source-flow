import unittest
from evaluation.quality import call_budget_panel as p
from evaluation.quality.call_budget_panel_rules import select


class PanelTests(unittest.TestCase):
    def test_scope(self):
        rows = list(p.cases())
        self.assertEqual(len(rows), 208)
        self.assertEqual(len({r['file'] for r in rows}), len(rows))
        self.assertEqual({len(r['sites']) for r in rows}, set(range(1, 17)))
        for lang in p.LANG:
            for role in p.ROLES:
                self.assertEqual({r['truth']['comparison'] for r in rows
                                  if r['language'] == lang and r['role'] == role},
                                 {'within-limit','over-limit','crosses-limit','unknown'})

    def test_selection(self):
        for row in p.cases():
            self.assertEqual(p.locate(row)['exact'], True, row['file'])

    def test_no_comment_match(self):
        source = '# readTile()\ndef f():\n    other()\n    readTile()\n'
        _, found = select('python', source)
        self.assertEqual(len(found), 1)
        self.assertEqual(len(found[0]['sites']), 1)
        self.assertEqual(found[0]['sites'][0]['start'],source.rindex('readTile'))

    def test_judge(self):
        row = next(p.cases())
        fact = dict(row['truth'],evidence=[
            dict(file=row['file'],role='call',byteOffset=s,
                 line=1+row['source'].encode()[:s['start']].count(b'\n'))
            for s in row['sites']])
        self.assertEqual(p.judge(row,fact),'pass')
        self.assertEqual(p.judge(row,dict(fact,evidence=[])),'evidence')
        self.assertEqual(p.judge(row,dict(fact,minCount='99')),'bounds-or-comparison')
        guard = next(r for r in p.cases() if not r['truth']['complete'])
        self.assertEqual(p.judge(guard,guard['truth']),'missing-reasons')
        self.assertEqual(p.judge(guard,dict(guard['truth'],reasons=['unsupported'])),'pass')

    def test_oracle(self):
        plan = [('warm',2,1,False),('warm',0,4,False)]
        self.assertEqual(p.oracle(plan,3),dict(complete=True,minCount='2',
                                               maxCount='5',comparison='crosses-limit'))
        self.assertEqual(p.compare(2,5,5),'within-limit')
        self.assertEqual(p.compare(2,5,1),'over-limit')
        self.assertEqual(p.compare(2,5,2),'crosses-limit')
