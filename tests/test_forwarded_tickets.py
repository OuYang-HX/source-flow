"""Protocol identity through direct wrapper definitions. No target is run."""
import unittest

from jstring import Inspector
from tests.test_ticket_returns import example, query


def wrapped(ext):
    prefix, fn, suffix = example(ext)
    start = {"java": "static ", "go": "func pick"}.get(ext, "")
    leaf = prefix[prefix.index(start):]
    helper = leaf.replace("pick(", "wrap(")
    if ext == "rs":
        helper = helper.replace("{b}", "{pick(b,a)}")
    else:
        helper = helper.replace("return b", "return pick(b,a)")
    return prefix + helper, fn.replace("pick(x,y)", "wrap(x,y)"), suffix


def run(ext, *, parts=None, option="forwarded", view=None):
    prefix, fn, _ = parts or wrapped(ext)
    base, old, _ = example(ext)
    return query(ext, [(base, prefix), (old, fn)], mode=option, view=view)


class ForwardedTickets(unittest.TestCase):
    def test_frames(self):
        for ext in ("java", "py", "js", "ts", "tsx", "ets", "go", "rs", "c", "cpp"):
            with self.subTest(ext=ext):
                result = run(ext)
                self.assertTrue(result["complete"], result["reasons"])
                self.assertEqual(result["states"], [[1, 0]])
                self.assertFalse(run(ext, option="parameters")["complete"])
                outer = result["slots"][2]["writes"][0]["returnLink"]
                inner, = outer["forwarded"]
                self.assertEqual([outer["parameterIndex"], inner["parameterIndex"]], [0, 1])
                self.assertEqual(inner["argumentByteOffset"], outer["returnedByteOffset"])
                data = "".join(wrapped(ext)).encode()
                for edge, expected in [(outer, b"a"), (inner, b"b")]:
                    for key in ("parameterByteOffset", "returnedByteOffset"):
                        span = edge[key]
                        self.assertEqual(data[span["start"]:span["end"]], expected)

    def test_distinct_invocations_and_detached_evidence(self):
        prefix, fn, suffix = wrapped("js")
        fn = fn.replace("draw(z)", "z=wrap(y,x); draw(z)")
        parts = prefix, fn, suffix
        view = Inspector({"Art.js": "".join(parts)})
        result = run("js", parts=parts, view=view)
        self.assertEqual(result["states"], [[0, 1]])
        first, second = result["slots"][2]["writes"]
        self.assertEqual((first["sourceSlot"], second["sourceSlot"]), (0, 1))
        first["returnLink"]["forwarded"][0].clear()
        self.assertTrue(second["returnLink"]["forwarded"][0])
        again = run("js", parts=parts, view=view)
        self.assertTrue(again["slots"][2]["writes"][0]["returnLink"]["forwarded"][0])

    def test_alias_snapshot_across_rebinding(self):
        prefix, fn, suffix = wrapped("ts")
        fn = fn.replace("paint()", "paint(test:boolean)").replace(
            "let z=wrap(x,y);", "if(test){x=y;} let z=wrap(x,y); x=y;")
        self.assertEqual(run("ts", parts=(prefix, fn, suffix))["states"], [[0, 1], [1, 0]])

    def test_direct_is_a_chain_of_one(self):
        result = query("py", mode="forwarded")
        self.assertEqual(result["states"], [[0, 1]])
        self.assertEqual(result["slots"][2]["writes"][0]["returnLink"]["forwarded"], [])

    def test_unsupported_frames_do_not_export_partial_edges(self):
        prefix, fn, suffix = wrapped("js")
        for token in ("wrap(a,b)", "pick(b+0,a)", "pick(a,0)", "pick(a,free)", "side(b,a)",
                      "pick(a,a=b)", "pick(pick(b,a),b)", "pick(a)", "pick(b,a)+1"):
            with self.subTest(token=token):
                result = run("js", parts=(prefix.replace("pick(b,a)", token), fn, suffix))
                self.assertFalse(result["complete"])
                self.assertEqual(result["status"], "unknown")
                for k in ("slots", "states", "witnesses", "events", "tickets"):
                    self.assertEqual(result[k], [])
        shadow = prefix.replace("wrap(a,b)", "wrap(pick,b)").replace("pick(b,a)", "pick(b,pick)")
        self.assertFalse(run("js", parts=(shadow, fn, suffix))["complete"])

    def test_depth_and_call_limits(self):
        prefix, fn, suffix = wrapped("js")
        last = "wrap"
        for level in range(3, 8):
            prefix += f"function h{level}(a,b){{return {last}(a,b);}}\n"
            last = "h" + str(level)
            result = run("js", parts=(prefix, fn.replace("wrap(", last + "("), suffix))
            self.assertEqual(result["complete"], level <= 6, result["reasons"])
        self.assertIn("depth limit", result["reasons"][0])
        prefix, fn, suffix = wrapped("js")
        for count in (8, 9):
            body = fn.replace("draw(z)", "z=wrap(y,x);" * (count-1) + "draw(z)")
            result = run("js", parts=(prefix, body, suffix))
            self.assertEqual(result["complete"], count == 8, result["reasons"])
        self.assertIn("call limit", result["reasons"][0])
