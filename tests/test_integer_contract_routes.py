"""Joint palette arguments retain their input and call route."""
from unittest import TestCase

from jstring import Inspector, Request


FACT = "integer_contract"
TERM = "emit(a,b,c)"
SUM = dict(arguments=[1, 1, -1], operator="<=", constant=0)
POLICY = dict(domains=[[0, 4], [0, 4]], constraints=[SUM], callers="snapshot", helpers="snapshot")
JAVA = {
    "Panel.java": "class Panel { static void show(int a,int b,int c) { emit(a,b,c); } }",
    "Band.java": "class Band { static void mix(int u,int v,int w) { Panel.show(v,u,w); } }",
    "Board.java": """class Board {
        static void draw(int x,int y) {
            if (x > y) { return; }
            Band.mix(x,y,Ink.total(x,y));
        }
    }""",
    "Ink.java": "class Ink { static int total(int p,int q) { return p+q; } }",
}
PANEL = "def show(a,b,c):\n    emit(a,b,c)\n"


def observe(view, path, source, policy=POLICY):
    start = source.encode().index(TERM.encode())
    query = Request(path, start, start + len(TERM), FACT, policy)
    return view.decide(query).answer["facts"][FACT]


class IntegerContractRoutes(TestCase):
    def check(self, fact, routes, violations, failures, first):
        self.assertEqual(fact["comparison"], "present" if violations else "absent")
        self.assertEqual(fact["reachedByRoute"], routes)
        self.assertEqual(fact["reached"], sum(routes))
        self.assertEqual(fact["violations"], violations)
        self.assertEqual(fact["failedByConstraint"], failures)
        self.assertEqual(fact["firstViolation"], first)

    def test_guard_and_permutation_survive_helper_only_edit(self):
        view = Inspector(JAVA)
        target = "Panel.java"
        self.check(observe(view, target, JAVA[target]), [15], 0, [0], None)
        # Among x <= y, only the five diagonal inputs still meet x+y <= 2*x.
        edited = {**JAVA, "Ink.java": JAVA["Ink.java"].replace("p+q", "p+p")}
        changed = observe(view.updated(edited), target, JAVA[target])
        self.check(changed, [15], 10, [10],
                   dict(route=0, inputs=[0, 1], arguments=[1, 0, 0], constraints=[0]))

    def test_alternative_calls_never_mix_columns(self):
        board = """from panel import show
def draw(x,y):
    if x <= y:
        show(x,0,x)
    else:
        show(0,y,y)
"""
        view = Inspector({"board.py": board, "panel.py": PANEL})
        self.check(observe(view, "panel.py", PANEL), [15, 10], 0, [0], None)

    def test_independent_roots_count_the_same_input_separately(self):
        board = """from panel import show
def light(x,y):
    show(x,y,x+y)
def dark(x,y):
    show(x,y,7)
"""
        view = Inspector({"board.py": board, "panel.py": PANEL})
        self.check(observe(view, "panel.py", PANEL), [25, 25], 1, [1],
                   dict(route=1, inputs=[4, 4], arguments=[4, 4, 7], constraints=[0]))

    def test_one_violation_per_input_even_if_both_constraints_fail(self):
        source = "def draw(x,y):\n    a=x\n    b=y\n    c=4\n    emit(a,b,c)\n"
        cap = dict(arguments=[1, 0, 0], operator="<=", constant=2)
        policy = dict(domains=POLICY["domains"], constraints=[SUM, cap])
        fact = observe(Inspector({"draw.py": source}), "draw.py", source, policy)
        # Ten fail each test, seven fail both.
        self.assertEqual(fact["comparison"], "present")
        self.assertEqual((fact["reached"], fact["violations"]), (25, 13))
        self.assertEqual(fact["failedByConstraint"], [10, 10])

    def test_missing_helper_cannot_certify_arrivals(self):
        files = {path: text for path, text in JAVA.items() if path != "Ink.java"}
        fact = observe(Inspector(files), "Panel.java", files["Panel.java"])
        self.assertEqual(fact["comparison"], "unknown")
