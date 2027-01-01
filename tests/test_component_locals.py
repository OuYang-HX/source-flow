"""Small independent calls in source-only drawing functions."""
import unittest

from jstring import Inspector, Request


def inspect(source, expr, boundary="snapshot", returns="locals", **kwargs):
    data = source.encode()
    start = data.rindex(expr.encode())
    mode = dict(boundary=boundary, returns=returns, selection="argument", operators="eager", **kwargs)
    q = Request("art.py", start, start + len(expr.encode()), "argument_sources", mode)
    return Inspector({"art.py": source}).decide(q).to_dict()


def fact(decision):
    return decision["answer"]["facts"]["argument_sources"]


class ComponentLocals(unittest.TestCase):
    def test_repeated_calls_have_distinct_bindings(self):
        source = ("def draw(v):\n    pass\n\ndef mix(n):\n    t = n + 2\n    u = t * t\n    return u\n"
                  "def stamp(k):\n    draw(mix(3) + mix(k))\n")
        expr = "mix(3) + mix(k)"
        for boundary in ("snapshot", "function"):
            old = inspect(source, expr, boundary, "expressions")
            self.assertNotEqual(old["reason"], "solved")
            reply = inspect(source, expr, boundary)
            self.assertEqual(reply["reason"], "solved", reply)
            result = fact(reply)
            self.assertEqual(result["comparison"], "parameter-component")
            self.assertEqual(result["returns"], "locals")
            nodes = result["nodes"]
            calls = [n for n in nodes if n["kind"] == "call-return"]
            self.assertEqual([n["comparison"] for n in calls], ["literal-only", "parameter-component"])
            rhs = [n for n in nodes if n["site"]["byteOffset"]["start"] == source.index("n +") and
                   n["kind"] == "binary"]
            self.assertEqual([n["frame"] for n in rhs], [c["id"] for c in calls])
            reads = [n for n in nodes if n.get("frame") is not None and n["kind"] == "read"]
            self.assertEqual(len(reads), 6)
            self.assertTrue(all("definition" in n["edges"][0] for n in reads))

    def test_no_formals_and_nested_local(self):
        source = ("def scale(x):\n    n = x - 1\n    return n\n"
                  "def width():\n    a = 6\n    b = scale(a)\n    return b\n"
                  "def stamp():\n    draw(width())\n")
        answer = inspect(source, "width()")
        self.assertEqual(answer["reason"], "solved", answer)
        self.assertEqual(fact(answer)["comparison"], "literal-only")
        self.assertEqual(sum(n["kind"] == "call-return" for n in fact(answer)["nodes"]), 2)

    def test_unsupported_prefix_never_certifies(self):
        for snippet in ("a = unknown()\n    b = x", "b = b + x", "b = x\n    b = 8",
                        "x = 1\n    b = x", "b = z\n    z = x", "b = pick(x)",
                        "a, b = x, 3", "b = x\n    effect(x)", "b = x if x else 2"):
            source = f"def pick(x):\n    {snippet}\n    return b\n\ndef stamp():\n    draw(pick(1))\n"
            for boundary in ("function", "snapshot"):
                with self.subTest(prefix=snippet, boundary=boundary):
                    answer = inspect(source, "pick(1)", boundary)
                    self.assertEqual(answer["reason"], "unsupported", answer)
                    self.assertEqual(fact(answer)["nodes"], [])

    def test_bounded_prefix(self):
        body = "".join(f"    x{i} = {('x'+str(i-1)) if i else 2}\n" for i in range(17))
        src = f"def choose():\n{body}    return x16\n\ndef stamp():\n    draw(choose())\n"
        reply = inspect(src, "choose()")
        self.assertEqual(reply["reason"], "exhausted", reply)
        self.assertFalse(fact(reply)["nodes"])

    def test_structural_storage_does_not_infer_rust_width(self):
        for stmt, reason in (("let y = x + 3;", "solved"),
                             ("let y: i32 = x * 2;", "solved"),
                             ("let y = &x;", "unsupported"),
                             ("let y: i64 = x as i64;", "unsupported"),
                             ("let mut y = x;", "unsupported"),
                             ("let y = x as i32;", "unsupported")):
            with self.subTest(statement=stmt):
                src = ("fn pixel(x:i32)->i32{" + stmt + " y}\n"
                       "fn paint(size:i32){draw(pixel(size));}\n")
                start = src.index("pixel(size)")
                mode = dict(boundary="function", selection="argument", returns="locals", operators="eager")
                req = Request("art.rs", start, start + len("pixel(size)"), "argument_sources", mode)
                result = Inspector({"art.rs": src}).decide(req).to_dict()
                self.assertEqual(result["reason"], reason, result)
                if reason == "solved":
                    self.assertEqual(fact(result)["comparison"], "parameter-component")
                else:
                    self.assertFalse(fact(result)["nodes"])
