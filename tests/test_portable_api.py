"""Check the public snapshot boundary separately from the frozen oracles."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.cli import main
from jstring.inspection import STANDARD

_TABLE = ("// 图表\nclass Seat {static int sum(int row, int col){return row+col;}"
          " static int place(int a, int b) {int i = a; int j = b; return sum(j, i);}}")


def _pos(source, word):
    text, token = source.encode(), word.encode()
    start = text.index(token)
    return dict(start=start, end=start+len(token))


def _roles(source):
    a, b = (_pos(source, text) for text in ("a,", "b)"))
    a["end"] -= 1
    b["end"] -= 1
    return dict(target=_pos(source, "sum"), pairs=[
        dict(parameter=_pos(source, "row"), source=a),
        dict(parameter=_pos(source, "col"), source=b),
    ])


class PortableAPI(unittest.TestCase):
    def setUp(self):
        self.source = _TABLE
        self.view = Inspector({"Seat.java": self.source})
        self.roles = _roles(self.source)
        self.at = ("Seat.java", *_pos(self.source, "sum(j, i)").values())

    def compare(self, roles):
        return self.view.assess(*self.at, fact="argument_origins", contract=roles)["facts"]["argument_origins"]

    def test_origins_remain_independent_of_project_roles(self):
        self.assertNotIn("argument_origins", STANDARD)
        plain = self.view.at(*self.at, facts="argument_origins")["facts"]["argument_origins"]
        self.assertNotIn("verdict", plain)
        result = self.compare(self.roles)
        self.assertEqual(result["verdict"], "permuted")
        self.assertTrue(all(not x["matches"] for x in result["arguments"]))
        result["arguments"][0]["origin"]["byteOffset"].clear()
        result["arguments"][1]["path"].clear()
        self.assertEqual(self.compare(self.roles)["verdict"], "permuted")
        left, right = self.roles["pairs"]
        left["source"], right["source"] = right["source"], left["source"]
        self.assertEqual(self.compare(self.roles)["verdict"], "matched")
        self.assertEqual(self.view.at(*self.at, facts="argument_origins")["facts"]["argument_origins"], plain)

    def test_stale_target_or_partial_roles_are_not_a_verdict(self):
        for body in (dict(self.roles, target=_pos(_TABLE, "place")),
                     dict(self.roles, pairs=self.roles["pairs"][:1]),
                     dict(self.roles, pairs=self.roles["pairs"][:1] * 2)):
            item = self.compare(body)
            self.assertFalse(item["complete"])
            self.assertEqual(item["verdict"], "unknown")
            self.assertTrue(item["reasons"])

    def test_roles_are_closed_and_exact(self):
        for body in (dict(self.roles, hint=True), dict(self.roles, pairs=[False]),
                     dict(self.roles, pairs=self.roles["pairs"]*17),
                     dict(self.roles, target=dict(start=True, end=3)),
                     dict(self.roles, target=dict(self.roles["target"], file="Other.java"))):
            with self.assertRaises(ValueError):
                self.compare(body)

    def test_cli_roles_and_language_specific_file_normalization(self):
        with patch.object(Path, "read_bytes", autospec=True, return_value=_TABLE.encode()) as read:
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                self.assertEqual(main(["inspect", "Seat.java", "--start", str(self.at[1]),
                                       "--end", str(self.at[2]), "--facts", "argument_origins",
                                       "--contract", json.dumps(self.roles)]), 0)
            self.assertEqual(read.call_count, 1)
            self.assertEqual(json.loads(buffer.getvalue())["facts"]["argument_origins"]["verdict"], "permuted")

    def test_argument_roles_cannot_be_inferred_from_an_unsupported_call(self):
        src = "def add(x,y): return x+y\ndef run(a,b): return add(b,a)\n"
        view = Inspector({"position.py": src})
        result = view.at("position.py", *_pos(src, "add(b,a)").values(), facts="argument_origins")
        item = result["facts"]["argument_origins"]
        self.assertFalse(item["complete"])
        self.assertNotIn("verdict", item)
        self.assertTrue(item["reasons"])

    def test_literal_arguments_require_a_live_call_block(self):
        for file, frame in (
            ("Plot.c", "int dot(int a,int b){return a+b;} int run(void){%sreturn dot(1,2);}"),
            ("Plot.java", "class Plot {static int dot(int a,int b){return a+b;}"
                          "static int run(){%sreturn dot(1,2);}}"),
        ):
            for before in ("", "return 3;"):
                source = frame % before
                call = _pos(source, "dot(1,2)")
                view = Inspector({file: source})
                result = view.at(file, *call.values(), facts="control,argument_origins")["facts"]
                fact = result["argument_origins"]
                self.assertIs(result["control"]["reachable"], not before)
                self.assertIs(fact["complete"], not before)
                if before:
                    self.assertEqual(fact["arguments"], [])
                    self.assertIn("unreachable call block", fact["reasons"])

    def test_widening_contract_has_mixed_result_for_an_unconstrained_value(self):
        src = "#include <stdint.h>\nint32_t convert(int8_t shade){return (int32_t)shade;}"
        view = Inspector({"tone.c": src})
        q = ("tone.c", *_pos(src, "(int32_t)shade").values())
        plain = view.at(*q, facts="extensions")
        for mode, effect in (("sign", "same-mode"), ("zero", "some-different")):
            item = view.assess(*q, fact="extensions", contract=dict(required=mode))["facts"]["extensions"]
            self.assertEqual(item["comparison"], dict(required=mode, effect=effect))
            item["evidence"].clear()
            self.assertEqual(view.at(*q, facts="extensions"), plain)
        for invalid in ("both", 0, [], None):
            with self.assertRaises(ValueError):
                view.assess(*q, fact="extensions", contract=dict(required=invalid))
        bad = view.assess(q[0], q[1]+1, q[2], fact="extensions", contract=dict(required="zero"))
        self.assertNotIn("comparison", bad["facts"]["extensions"])
