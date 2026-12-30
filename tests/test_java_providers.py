import unittest

import tree_sitter_java
from tree_sitter import Language, Parser

from jstring.decision_errors import Exhausted
from jstring.guard_values import UnmodeledCondition
from jstring.java_providers import build


def parse(source):
    return Parser(Language(tree_sitter_java.language())).parse(source.encode()).root_node


def owner(root):
    cls = next(n for n in root.named_children if n.type == "class_declaration")
    return cls.child_by_field_name("name")


class JavaProviders(unittest.TestCase):
    consumer = "class C { void run(){ for (;;) break; } }"
    provider = """public final class P {
        private static final int K = 1;
        public static final String S = "s";
        public static int f(final int n) { return n + K; }
    }"""

    def test_index(self):
        for prefix, use in [("", ""), ("package a;", "package a;"),
                            ("package a;", "package b; import a.P;")]:
            root = parse(prefix + self.provider)
            charges = []
            index = build(parse(use + self.consumer), root, owner(root), charges.append)
            self.assertEqual(charges, [root.descendant_count])
            self.assertEqual(index.owner, b"P")
            self.assertEqual(index.public, {b"S", b"f"})
            self.assertEqual({k: n.type for k, n in index.declarations.items()},
                             {b"K": "field_declaration", b"S": "field_declaration",
                              b"f": "method_declaration"})

    def test_visibility(self):
        root = parse("package a;" + self.provider)
        for pre in ["", "package b;", "import a.*;", "import static a.P.K;",
                    "package a; import b.P;", "import a.P; import x.C;",
                    "import a.P; class D{}", "import a.P; /*\\u000a*/"]:
            with self.subTest(pre=pre), self.assertRaises(UnmodeledCondition):
                build(parse(pre + self.consumer), root, owner(root), int)
        with self.assertRaises(UnmodeledCondition):
            build(parse("package a;" + self.consumer), root,
                  owner(parse("package a;" + self.provider)), int)

    def test_shape(self):
        for source in ["class P{}", "public class P<T>{}", "public class P extends X{}",
                       "public class P{} class Q{}", "public class String{}",
                       "import x.String; public class P{}", "public class P{",
                       "public class P{class Q{}}", "public class P{static final int k=1;}",
                       "public class P{public static int k=1;}",
                       "public class P{public static final int é=1;}",
                       "public class P{public static int f(){class D{} return 0;}}",
                       "public class P{public static int f(){return 1;}"
                       "private static int f(int x){return x;}}"]:
            root = parse(source)
            with self.subTest(source=source), self.assertRaises(UnmodeledCondition):
                build(parse(self.consumer), root, owner(root), int)

    def test_budget(self):
        for source in [self.provider + " " * 65536, "public class P{" + ";" * 4100 + "}",
                       "public class P{" + "".join(
                           f"public static final int k{i}=0;" for i in range(65)) + "}"]:
            root = parse(source)
            with self.assertRaises(Exhausted):
                build(parse(self.consumer), root, owner(root), int)

        def stop(n):
            raise RuntimeError("stop")

        root = parse("class P{}")
        with self.assertRaises(RuntimeError):
            build(parse(self.consumer), root, owner(root), stop)
