"""Inert drawing examples. Inspect the selected syntax without running C++."""
import unittest

from tree_sitter import Parser

from jstring.decision_errors import Exhausted, Unsupported
from jstring.languages import grammar
from jstring.receiver_identity import describe


def select(body, *, members="", modifier=""):
    prefix, token, suffix = body.split("|")
    start = f"struct Tile {{ {members} {modifier} void view(Tile *other) {{ " + prefix
    source = (start + token + suffix + " } };").encode()
    root = Parser(grammar("cpp")).parse(source).root_node
    if root.has_error:
        raise AssertionError(root)
    span = len(start.encode()), len((start + token).encode())
    node = root.named_descendant_for_byte_range(*span)
    if node.byte_range != span:
        raise AssertionError(node)
    return node


class ReceiverIdentity(unittest.TestCase):
    def test_copy_keeps_original_value(self):
        node = select("Tile *p = this; auto q = (p); Tile tile; p = &tile; print(|((q))|);")
        result = describe(node, "cpp")
        self.assertEqual(result["comparison"], "same")
        self.assertEqual(result["kind"], "receiver-identity")
        self.assertTrue(result["complete"])
        self.assertTrue(result["assumptions"])
        self.assertEqual(result["reasons"], [])
        self.assertEqual([row["role"] for row in result["evidence"]],
                         ["receiver", "write", "write", "selection"])
        for row in result["evidence"]:
            self.assertEqual(set(row), {"role", "line", "byteOffset"})
        self.assertEqual(result["evidence"][-1]["byteOffset"],
                         {"start": node.start_byte, "end": node.end_byte})

    def test_reads_and_assignments(self):
        for body, expected in [
            ("|this|->label();", "same"),
            ("auto *p = |this|;", "same"),
            ("auto p = this; p = nullptr; print(|p|);", "distinct"),
            ("Tile tile{}; Tile *p = &(tile); auto alias = p; print(|alias|);", "distinct"),
            ("Tile tile; Tile *p = this; p = (&tile); print((|p|));", "distinct"),
            ("Tile *p = nullptr; p = (this); print(|p|); label();", "same"),
            ("auto p = this; !|p|;", "same"),
        ]:
            with self.subTest(body=body):
                self.assertEqual(describe(select(body), "cpp")["comparison"], expected)

    def test_boundaries(self):
        for body in [
            "print(|other|);",
            "auto p = other; print(|p|);",
            "auto p = this; label(); print(|p|);",
            "auto p = this; auto &alias = p; print(|p|);",
            "auto p = this; if (other) p = nullptr; print(|p|);",
            "{ auto p = this; print(|p|); }",
            "auto p = this; print(|p|, label());",
            "Tile *p; print(|p|);",
            "auto |p| = this;",
            "auto p = this; |p| = nullptr;",
            "Tile tile; print(|tile|);",
            "auto p = this; print(|p|->color);",
            "auto p = this; print(|(other ? p : this)|);",
        ]:
            with self.subTest(body=body), self.assertRaises(Unsupported):
                describe(select(body), "cpp")
        with self.assertRaises(Unsupported):
            describe(select("print(|this|);", modifier="static"), "cpp")
        with self.assertRaises(Unsupported):
            describe(select("Tile tile; auto p = &tile; print(|p|);",
                            members="Tile *operator&();"), "cpp")
        with self.assertRaises(Unsupported):
            describe(select("print(|this|);"), "c")

    def test_limits(self):
        for body in ["auto p = this;" + "p = this;" * 128 + "print(|p|);",
                     "print(|" + "(" * 17 + "this" + ")" * 17 + "|);",
                     "/*" + "x" * 131072 + "*/ print(|this|);"]:
            with self.assertRaises(Exhausted):
                describe(select(body), "cpp")
