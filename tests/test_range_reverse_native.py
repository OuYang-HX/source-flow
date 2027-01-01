"""Trace an integer drawing observation back to a supplied native caller."""
from unittest import TestCase

from jstring import Inspector, Request


FACT = "guarded_range"
OPTIONS = dict(selection="argument", argument=0, callers="snapshot",
               minParameter=0, maxParameter=4, minAllowed=0, maxAllowed=4)


def drawings():
    yield ("art/board.go", "art/hue.go",
           "package art\nfunc draw(x int) { view(x+1) }\n",
           "package art\nfunc view(t int) { emit(t) }\n")
    yield ("art/lib.rs", "art/hue.rs",
           "mod hue; fn draw(x:i32) { hue::view(x+1); }",
           "pub fn view(t:i32) { emit(t); }")
    for ext in ("c", "cpp"):
        yield ("art/board." + ext, "art/hue." + ext,
               "void view(int t); void draw(int x) { view(x+1); }",
               "void view(int t) { emit(t); }")


def observe(view, target, body, **changes):
    start = body.encode().index(b"emit(t)")
    request = Request(target, start, start + len(b"emit(t)"), FACT, dict(OPTIONS, **changes))
    return view.decide(request).answer["facts"][FACT]


class ReverseNative(TestCase):
    def test_cross_file_route_and_caller_only_edit(self):
        for root, target, source, body in drawings():
            with self.subTest(root=root):
                view = Inspector({root: source, target: body})
                fact = observe(view, target, body)
                self.assertEqual((fact["comparison"], fact["reached"], fact["above"]),
                                 ("present", 5, 1))
                edge = fact["routes"][0][0]
                self.assertEqual((edge["sourceFile"], edge["targetFile"]), (root, target))
                edited = view.updated({root: source.replace("x+1", "x"), target: body})
                after = observe(edited, target, body)
                self.assertEqual((after["comparison"], after["reached"], after["above"]),
                                 ("absent", 5, 0))

    def test_missing_prototype_or_module_declaration(self):
        for root, target, source, body in drawings():
            if root.endswith(".go"):
                continue
            with self.subTest(root=root):
                source = source.split(";", 1)[1]
                view = Inspector({root: source, target: body})
                self.assertEqual(observe(view, target, body)["comparison"], "unknown")

    def test_recursive_caller_has_no_independent_root(self):
        for root, target, source, body in drawings():
            with self.subTest(root=root):
                if root.endswith(".go"):
                    branch = "if x > 1 { draw(x-1) } else { view(x+1) }"
                elif root.endswith(".rs"):
                    branch = "if x > 1 { draw(x-1); } else { hue::view(x+1); }"
                else:
                    branch = "if (x > 1) { draw(x-1); } else { view(x+1); }"
                source = source.split("{", 1)[0] + "{ " + branch + " }\n"
                view = Inspector({root: source, target: body})
                self.assertEqual(observe(view, target, body)["comparison"], "unknown")

    def test_go_caller_argument_uses_third_file(self):
        body = "package art\nfunc view(t int) { emit(t) }\n"
        view = Inspector({
            "art/board.go": "package art\nfunc draw(x int) { view(gain(x)) }\n",
            "art/gain.go": "package art\nfunc gain(n int) int { return n+2 }\n",
            "art/hue.go": body,
        })
        fact = observe(view, "art/hue.go", body, helpers="snapshot")
        self.assertEqual((fact["comparison"], fact["reached"], fact["above"]), ("present", 5, 2))
