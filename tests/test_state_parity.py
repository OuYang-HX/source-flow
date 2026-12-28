"""Cross-grammar layout calculations with fixed answers, parsed as source only."""
import unittest

from jstring import Inspector


RESULT = "width + 3"


def layouts(left, right, operation):
    arms = f"{{ width = {left}; }} else {{ width = {right}; }}"
    update = f"width = width {operation}"
    body = f"if (flag) {arms} {update}; return {RESULT};"
    yield "java", "class Panel { static int draw(boolean flag, int other){ int width=1;" + body + "}}"
    yield "c", "int draw(int flag, int other){ int width=1;" + body + "}"
    yield "cpp", "int draw(bool flag, int other){ int width=1;" + body + "}"
    yield "js", "function draw(flag, other){ let width=1;" + body + "}"
    for ext in ("ts", "tsx", "ets"):
        yield ext, "function draw(flag:boolean, other:number):number{ let width:number=1;" + body + "}"
    yield "rs", ("fn draw(flag:bool, other:i32)->i32 { let mut width=1; "
                 f"if flag {arms} {update}; {RESULT} }}")
    yield "go", ("package ui\nfunc draw(flag bool, other int) int { width:=1; "
                 f"if flag {arms}; {update}; return {RESULT} }}")
    yield "py", f"""def draw(flag, other):
    width = 1
    if flag:
        width = {left}
    else:
        width = {right}
    {update}
    return {RESULT}
"""


class StateParityTests(unittest.TestCase):
    def check_result(self, ext, src, expected):
        file = "panel." + ext
        inspector = Inspector({file: src})
        self.assertFalse(inspector.evaluator.root_of(file).has_error, src)
        token = RESULT.encode()
        start = src.encode().rindex(token)
        answer = inspector.at(file, start, start + len(token), facts="state,constraints")
        self.assertIn("byteOffset", answer)  # A missed selection must not pass the unknown cases.
        facts = answer["facts"]
        state, constraints = facts["state"], facts["constraints"]
        if expected is None:
            self.assertFalse(state["complete"], state)
            self.assertTrue(state["reasons"])
            self.assertNotIn("value", state)
            self.assertNotIn("interval", constraints)
            return
        self.assertTrue(state["complete"], state)
        self.assertEqual(state["kind"], "finite" if isinstance(expected, list) else "integer")
        self.assertEqual(state["value"], expected)
        values = expected if isinstance(expected, list) else [expected]
        self.assertTrue(constraints["complete"], constraints)
        self.assertEqual(constraints["interval"], {"lower": min(values), "upper": max(values)})

    def test_join_then_update(self):
        for left, right, operation, expected in [
            (8, 4, "* 2", [11, 19]),
            (6, 6, "- 2", 7),
            (8, 4, "* 0", 3),
            (8, "other", "* 2", None),
        ]:
            for ext, src in layouts(left, right, operation):
                with self.subTest(ext=ext, left=left, right=right, operation=operation):
                    self.check_result(ext, src, expected)

    def test_sql_single_row_projections_for_each_arm(self):
        for value, expected in [(8, 19), (4, 11)]:
            with self.subTest(value=value):
                query = f"WITH box AS (SELECT {value} * 2 AS width) SELECT {RESULT} FROM box;"
                self.check_result("sql", query, expected)
        self.check_result("sql", f"SELECT {RESULT} FROM external_layout;", None)
