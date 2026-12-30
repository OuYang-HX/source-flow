"""Only parse classroom drawing snippets supplied as text."""
import unittest

from jstring.transfer_graph import describe
from jstring.structure import enclosing
from tests.test_input_transfer import PAINT, fixture


def graph(source, **limits):
    _, callers, select = fixture(source, **limits)
    node = select("art.py", b"tone")
    unit = callers.unit_for(enclosing(node), "python")
    return describe(callers, "art.py", node, unit, entry_file="art.py",
                    entry=select("art.py", b"color"))


def expand(nodes, idx=0, prefix=()):
    node = nodes[idx]
    if "choices" in node:
        for choice in node["choices"]:
            yield from expand(nodes, choice["to"], (*prefix, *choice["steps"]))
    else:
        yield dict(steps=list(prefix), calls=[s["call"] for s in prefix if "call" in s],
                   relation=node["relation"], origin=node["origin"])


def layers(width, depth):
    source = PAINT
    target = "paint"
    for i in range(depth):
        name = "top" if i == depth - 1 else f"tile{i}"
        arg = "color" if name == "top" else "x"
        source += f"def {name}({arg}):\n" + f" {target}({arg})\n" * width
        target = name
    return source


class GraphTests(unittest.TestCase):
    def failure(self, row, status):
        self.assertEqual(row["status"], status, row["reasons"])
        self.assertFalse(row["complete"])
        self.assertEqual(row["comparison"], "unknown")
        self.assertTrue(row["reasons"])
        self.assertEqual(row["nodes"], [])
        self.assertFalse({"root", "pathCount", "relationCounts"} & row.keys())

    def test_equivalence(self):
        source = PAINT + ("def tile(a,b):\n paint(b)\n paint(7)\n paint(7)\n"
                          "def top(color,alt):\n x=color\n if alt: x=alt\n tile(1,x)\n tile(2,color)")
        row = graph(source)
        old = fixture(source)[0]()
        self.assertEqual(row["comparison"], "mixed")
        self.assertEqual(list(expand(row["nodes"])), old["routes"])
        self.assertEqual(row["relationCounts"], dict(entry="2", other="1", literal="4"))

    def test_parallel(self):
        row = graph(layers(14, 6))
        self.assertEqual(row["pathCount"], str(14**6))
        self.assertEqual(len(row["nodes"]), 7)
        self.assertEqual(row["relationCounts"]["entry"], row["pathCount"])
        self.failure(graph(layers(15, 6)), "exhausted")

    def test_recursion(self):
        for arg in ("b", "7"):
            source = PAINT + (f"def tile(a,b):\n paint(a)\n tile({arg},a)\n"
                              "def top(color): tile(color,color)")
            self.failure(graph(source), "unsupported")

    def test_shared_suffix(self):
        source = PAINT + ("def tile(x): paint(x)\n"
                          "def frame(y):\n paint(y)\n tile(y)\n"
                          "def top(color): frame(color)")
        self.failure(graph(source, max_depth=2), "exhausted")
        self.assertEqual(graph(source, max_depth=3)["pathCount"], "2")

    def test_steps(self):
        def chain(name, target, n):
            copies = "".join(f" x{i+1}=x{i}\n" for i in range(n))
            return f"def {name}(x0):\n" + copies + f" {target}(x{n})\n"
        for n in (22, 23):
            source = PAINT + chain("tile", "paint", n)
            source += "def frame(y):\n paint(y)\n tile(y)\n"
            source += chain("top", "frame", 23).replace("x0", "color")
            row = graph(source)
            if n == 22:
                self.assertEqual(row["pathCount"], "2", row["reasons"])
            else:
                self.failure(row, "exhausted")

    def test_literal_states(self):
        def drawing(n):
            return PAINT + "def tile(x):\n" + " paint(7)\n" * n + "def top(color): tile(color)"
        row = graph(drawing(31))
        self.assertEqual(len(row["nodes"]), 63)
        self.assertEqual(row["relationCounts"]["literal"], "31")
        self.failure(graph(drawing(32)), "exhausted")

    def test_invalid_after_valid(self):
        source = PAINT + "def top(color):\n paint(color)\n paint(color+1)"
        self.failure(graph(source), "unsupported")
