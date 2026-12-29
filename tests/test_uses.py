"""One selected Java local destination, with exact post-commit evidence."""
import json
import unittest
from unittest.mock import patch

from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls
from jstring.uses import describe


def _query(body, result="int"):
    file = "Tile.java"
    marked = f"class Tile {{ {result} area(boolean p,boolean q){{ {body} }} }}"
    at = len(marked[:marked.index("@")].encode())
    source = marked.replace("@", "")
    view = Inspector({file: source})
    ev = view.evaluator
    node = ev.exact_node(file, at, at+1)
    unit = view._unit(enclosing(node), "java")
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, file, node, unit


def _fact(body, result="int"):
    return describe(*_query(body, result))


class JavaUseTests(unittest.TestCase):
    def assertProof(self, answer, expected):
        self.assertEqual(answer["status"], expected)
        self.assertTrue(answer["complete"])
        self.assertEqual(answer["reasons"], [])
        self.assertEqual(answer["definition"]["file"], "Tile.java")
        self.assertEqual(bool(answer["firstUses"]), expected == "must")
        self.assertEqual(bool(answer["stops"]), expected == "never")

    def assertOpaque(self, answer):
        self.assertEqual(answer["status"], "unknown")
        self.assertFalse(answer["complete"])
        self.assertTrue(answer["reasons"])
        self.assertIsNone(answer["definition"])
        self.assertEqual(answer["firstUses"] + answer["stops"], [])

    def test_the_destination_own_operands_precede_commit(self):
        for write in ("@n=n+4", "@n-=n", "--@n", "@n++"):
            with self.subTest(write=write):
                self.assertProof(_fact(f"int n=3; {write}; return 1;"), "never")
                self.assertProof(_fact(f"int n=3; {write}; return n;"), "must")
        self.assertProof(_fact("int @n=5; n=n-1; return 0;"), "must")

    def test_compound_lhs_precedes_rhs_and_new_definition(self):
        flow, file, node, unit = _query("int @n=3; n*=n; return n;")
        value = describe(flow, file, node, unit)
        self.assertProof(value, "must")
        first, = value["firstUses"]
        read = unit.reaching.use_nodes[first["id"]]
        self.assertEqual(read, read.parent.child_by_field_name("left"))
        self.assertEqual(first["file"], file)
        self.assertEqual(first["slot"], value["definition"]["slot"])
        self.assertProof(_fact("int @n=3; int y=7; y-=n; return y;"), "must")

    def test_same_statement_is_ordered_by_declarator(self):
        a = _fact("int @n=7, m=n+1, k=m; return k;")
        self.assertProof(a, "must")
        self.assertEqual(a["definition"]["block"], a["firstUses"][0]["block"])
        self.assertProof(_fact("int m=5, @n=m+3, k=m; return k;"), "never")

    def test_exclusive_conditional_arms_and_first_reads(self):
        both = _fact("int @n=7; int y=p ? n+1 : 2*n; return y;")
        self.assertProof(both, "must")
        self.assertEqual(len(both["firstUses"]), 2)
        single = _fact("int @n=7; int y=n+(p ? n : 1); return y;")
        self.assertProof(single, "must")
        self.assertEqual(len(single["firstUses"]), 1)
        self.assertProof(_fact("int @n=7; n=false ? n+1 : 0; return n;"), "never")

    def test_only_unread_guard_outcomes_continue(self):
        for expression in ("p && n>0", "!(p || n<3)", "p ? (n==2) : false"):
            with self.subTest(expression=expression):
                answer = _fact(f"int @n=4; if({expression}) return 1; return n;")
                self.assertProof(answer, "must")
                self.assertEqual(len(answer["firstUses"]), 2)
        self.assertProof(_fact("int @n=4; if(p || n>0) return n; return 1;"), "must")
        self.assertProof(_fact("int @n=4; if(false && n>0) return n; return 1;"), "never")

    def test_short_circuit_differs_from_eager_boolean_operation(self):
        for op, left in (("&", "false"), ("|", "true")):
            self.assertProof(_fact(f"boolean @n=p; return {left} {op} n;", "boolean"), "must")
            self.assertProof(_fact(f"boolean @n=p; return {left} {op*2} n;", "boolean"), "never")

    def test_no_read_path_can_be_an_exit_overwrite_or_infinite(self):
        value = _fact("int @n=8; if(p) n=1; else if(q) return 0; else while(true){} return n;")
        self.assertProof(value, "never")
        self.assertEqual({s["kind"] for s in value["stops"]}, {"exit", "overwrite", "cycle"})
        self.assertProof(_fact("int @n=8; for(;;){}"), "never")
        self.assertProof(_fact("int @n=8; if(p){}else{} return n;"), "must")

    def test_mixed_paths_keep_both_kinds_of_evidence(self):
        for suffix, reason in (("if(p)return 0; return n;", "exit"),
                               ("while(p){} return n;", "cycle"),
                               ("n=q ? n : 4; return n;", "overwrite")):
            with self.subTest(suffix=suffix):
                value = _fact("int @n=1; " + suffix)
                self.assertFalse(value["complete"])
                self.assertEqual(value["status"], "unknown")
                self.assertTrue(value["reasons"] and value["firstUses"])
                self.assertEqual([s["kind"] for s in value["stops"]], [reason])

    def test_independent_literal_and_multiple_definitions(self):
        self.assertProof(_fact("int @n=4; int k=7; if(k>9)return n; return k;"), "never")
        self.assertProof(_fact("int @n=4; boolean b=true; if(b)return n; return 0;"), "must")
        value = _fact("int @n=4; int k=2; if(p)k=9; if(k>3)return n; return 0;")
        self.assertEqual(value["status"], "unknown")

    def test_cross_condition_correlations_remain_unresolved(self):
        for body in ("if(p)return n; if(!p)return n; return 0;",
                     "if(p && !p)return n; return 0;"):
            value = _fact("int @n=5; " + body)
            self.assertEqual(value["status"], "unknown")
            self.assertFalse(value["complete"])

    def test_opaque_boundaries_do_not_publish_partial_evidence(self):
        for suffix in (
            "int k=1/n; return k;", "read(n); return 0;", "int k=(int) scale; return n;",
            "if(p)return n; draw(); return 0;", "int k=(n=2); return k;",
            "if(p && ++n>0)return 1; return 0;", "try{return n;}finally{paint();}",
            "for(int x: cells){} return n;", "Integer k=null; int z=k; return n;",
            "int x; return x+n;", "return ((Integer)n);",
        ):
            with self.subTest(suffix=suffix):
                self.assertOpaque(_fact("int @n=1; " + suffix))
        self.assertProof(_fact("int @n=1; int k=n; paint(k); return k;"), "must")

    def test_destination_requires_an_explicit_valid_local_write(self):
        for body in (
            "int @n; return 1;", "int n=1; return @n;", "@p=false; return 1;",
            "return 1; int @n=3;", "final int @n=1; n=2; return n;",
            "final int n=1; @n=2; return n;", "int @n=measure(); return n;",
        ):
            with self.subTest(body=body):
                self.assertOpaque(_fact(body))

    def test_limits_keep_insufficient_evidence_unknown(self):
        for key in ("_WORK", "_EXPRESSION", "_EVIDENCE"):
            with self.subTest(key=key), patch("jstring.uses." + key, 1):
                self.assertOpaque(_fact("int @n=4; if(p)return n+2; return n-1;"))

    def test_snapshot_position_integrity_and_detached_output(self):
        args = _query("// 标签\n int @n=7894321; return n;")
        flow, file, node, unit = args
        value = describe(*args)
        self.assertProof(value, "must")
        self.assertEqual(value["definition"]["line"], 2)
        self.assertNotIn("7894321", json.dumps(value))
        value["definition"]["byteOffset"].clear()
        value["firstUses"][0]["byteOffset"].clear()
        again = describe(*args)
        self.assertEqual(again["definition"]["byteOffset"]["start"], node.start_byte)
        self.assertTrue(again["firstUses"][0]["byteOffset"])
        self.assertOpaque(describe(flow, "Another.java", node, unit))
        other = _query("// 标签\n int @n=7894322; return n;")
        self.assertOpaque(describe(flow, file, other[2], other[3]))
