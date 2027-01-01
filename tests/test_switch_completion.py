"""Parse isolated classroom switches without compiling or running Java."""

from unittest import TestCase

from tree_sitter import Parser

from jstring.languages import grammar
from jstring.switch_completion import inspect_switch


class SwitchCompletion(TestCase):
    def observe(self, body, *, expression=False):
        switch = "switch (tone) { " + body + " }"
        statement = ("int dot = " + switch + ";" if expression
                     else "for (int page = 0; page < 2; page++) { " + switch + " }")
        source = ("class Studio { void paint(int tone, boolean light) { "
                  + statement + " } }").encode()
        root = Parser(grammar("java")).parse(source).root_node
        self.assertFalse(root.has_error, root)
        start = source.index(b"switch")
        node = root.descendant_for_byte_range(start, start + 6)
        while node.type not in {"switch_statement", "switch_expression"}:
            node = node.parent
        events = []
        self.assertIsNone(inspect_switch(node, lambda *event: events.append(event)))
        return node, events

    def test_missing_default_and_adjacent_evidence(self):
        node, events = self.observe("case 1: tone = 2; case 2: tone = 3;")
        first, second = node.child_by_field_name("body").named_children
        self.assertEqual(events, [("switchNoDefault", node), ("switchFallthrough", first, second)])

    def test_empty_labels_comments_and_middle_default(self):
        _, events = self.observe("case 1: /* wet */ case 2: break; default: tone = 4; case 5: return;")
        self.assertEqual(len(events), 1)
        name, arm, following = events[0]
        self.assertEqual(name, "switchFallthrough")
        self.assertTrue(arm.text.startswith(b"default:"))
        self.assertTrue(following.text.startswith(b"case 5:"))

    def test_arrow_rules_and_switch_values(self):
        self.assertEqual(self.observe("case 1 -> tone = 2; default -> tone = 4;")[1], [])
        self.assertEqual(self.observe("case 1 -> 3; default -> 5;", expression=True)[1], [])
        node, events = self.observe("case 1 -> tone = 7;")
        self.assertEqual(events, [("switchNoDefault", node)])

    def test_sequence_and_blocks(self):
        for text in ("break;", "return;", "throw new IllegalStateException();", "continue;",
                     "{ int mark = 2; { tone = mark; break; } }",
                     "if (light) { return; } else { break; }",
                     "if (light) { tone = 3; } break;"):
            with self.subTest(body=text):
                self.assertEqual(self.observe("case 1: " + text + " default: break;")[1], [])

    def test_one_completing_route_suffices(self):
        for text in ("int ink = 4;", "{ tone = 1; }", "if (light) break;",
                     "if (light) { return; } else { tone = 2; }",
                     "if (light) { while (light) { break; } } else { tone = 3; }"):
            with self.subTest(body=text):
                node, events = self.observe("case 1: " + text + " default: break;")
                first, last = node.child_by_field_name("body").named_children
                self.assertEqual(events, [("switchFallthrough", first, last)])

    def test_unknown_flow_and_abrupt_suffix(self):
        loop = "while (light) { tone = 2; break; }"
        for text in (loop, "if (light) { return; } else { " + loop + " }"):
            node, events = self.observe("case 1: " + text + " default: break;")
            first = node.child_by_field_name("body").named_child(0)
            self.assertEqual(events, [("uncertainSwitch", first)])
        self.assertEqual(self.observe("case 1: " + loop + " break; default: break;")[1], [])

    def test_nested_default_does_not_cover_outer_switch(self):
        node, events = self.observe("case 1: switch (tone) { default: break; } break; case 2: break;")
        self.assertEqual(events, [("switchNoDefault", node)])

    def test_bounded_work(self):
        nested = "{" * 60 + "tone = 2;" + "}" * 60
        node, events = self.observe("case 1: " + nested + " default: break;")
        first = node.child_by_field_name("body").named_child(0)
        self.assertEqual(events, [("uncertainSwitch", first)])
        node, events = self.observe("case 1: " + "tone = 3; " * 2000 + "default: break;")
        self.assertEqual(events, [("uncertainSwitch", node)])
