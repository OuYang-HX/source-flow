"""Public decisions on drawing class source text only."""
import unittest

from jstring import Inspector, Reason, Request


def decide(body, *, parameters="", members="", header="", throws="", select=None):
    source = (f"{header} class Canvas {{ {members} void draw({parameters}) {throws} "
              f"{{ {body} }} }}")
    data = source.encode()
    start = data.rindex(b"assert" if select is None else select.encode())
    end = data.index(b";", start) + 1 if select is None else start + len(select.encode())
    return Inspector({"Canvas.java": source}).decide(
        Request("Canvas.java", start, end, "finite_assertions"))


class DrawingEdges(unittest.TestCase):
    def fact(self, body, reason=Reason.SOLVED, **kwargs):
        decision = decide(body, **kwargs)
        self.assertEqual(decision.reason, reason, decision.diagnostics)
        fact = decision.answer["facts"]["finite_assertions"]
        self.assertEqual(fact["status"], reason.value)
        self.assertIs(fact["complete"], reason == Reason.SOLVED)
        for mode in ("enabled", "disabled"):
            part = fact[mode]
            if reason != Reason.SOLVED:
                self.assertTrue(decision.diagnostics)
                self.assertEqual(part["rows"], {})
                self.assertEqual(part["witnesses"], [])
                continue
            self.assertEqual(part["totalVisits"], sum(part["visitCounts"]))
            self.assertEqual(part["failingInputs"], len(part["failureRows"]))
            if mode == "disabled":
                self.assertEqual(part["failureRows"], [])
                self.assertIsNone(part["laterFailureWitness"])
        return fact

    def test_third_visit_fails(self):
        f = self.fact("for(int i=0;i<4;i++){assert i<2;}")
        on = f["enabled"]
        self.assertEqual(on["verdict"], "always-pass")
        self.assertEqual(on["rows"]["passed"], [0])
        self.assertEqual(on["visitCounts"], [3])
        self.assertEqual(on["failureRows"], [0])
        later = on["laterFailureWitness"]
        self.assertEqual(later["visit"], 3)
        self.assertEqual(later["arguments"], [])
        self.assertEqual([e["value"] for e in later["path"] if e["kind"] == "assert"],
                         [True, True, False])
        self.assertEqual(f["disabled"]["visitCounts"], [4])

    def test_first_and_later_failure_rows(self):
        f = self.fact("for(int i=0;i<3;i++){assert ink && i==0;}", parameters="boolean ink")
        on = f["enabled"]
        self.assertEqual(on["verdict"], "mixed")
        self.assertEqual(on["rows"]["stopped"], [0])
        self.assertEqual(on["rows"]["passed"], [1])
        self.assertEqual(on["failureRows"], [0, 1])
        self.assertEqual(on["laterFailureWitness"]["arguments"], [True])
        self.assertEqual(on["visitCounts"], [1, 2])
        self.assertEqual(f["disabled"]["visitCounts"], [3, 3])

    def test_first_visit_after_two_iterations(self):
        f = self.fact("for(int i=0;i<4;i++){if(i>=2)assert i<2;}")
        self.assertEqual(f["enabled"]["visitCounts"], [1])
        self.assertIsNone(f["enabled"]["laterFailureWitness"])
        self.assertEqual(f["disabled"]["visitCounts"], [2])

    def test_previous_check_blocks_entry(self):
        f = self.fact("assert ink; for(int i=0;i<2;i++){assert i==0;}", parameters="boolean ink")
        self.assertEqual(f["enabled"]["rows"]["earlierStop"], [0])
        self.assertEqual(f["enabled"]["failureRows"], [1])
        self.assertEqual(f["disabled"]["visitCounts"], [2, 2])

    def test_previous_check_stops_second_iteration(self):
        f = self.fact("for(int i=0;i<3;i++){assert i==0; assert i<1;}")
        self.assertEqual(f["enabled"]["rows"]["passed"], [0])
        self.assertEqual(f["enabled"]["visitCounts"], [1])
        self.assertEqual(f["enabled"]["failureRows"], [])
        self.assertEqual(f["disabled"]["visitCounts"], [3])

    def test_break_and_return_before_target(self):
        f = self.fact("for(int i=0;i<2;i++){if(skip)break; if(done)return; assert true;}",
                      parameters="boolean skip, boolean done")
        for mode in ("enabled", "disabled"):
            self.assertEqual(f[mode]["rows"]["bypassed"], [1, 3])
            self.assertEqual(f[mode]["rows"]["returned"], [2])
            self.assertEqual(f[mode]["visitCounts"], [2, 0, 0, 0])

    def test_switch_break_keeps_loop(self):
        f = self.fact("for(int i=0;i<3;i++){switch(i){case 0:break; default:assert i==1;}}")
        self.assertEqual(f["enabled"]["laterFailureWitness"]["visit"], 2)
        self.assertEqual(f["disabled"]["visitCounts"], [2])

    def test_inner_break_keeps_outer_loop(self):
        f = self.fact("for(int i=0;i<3;i++){for(int j=0;j<3;j++){assert j==0; break;}}")
        self.assertEqual(f["enabled"]["visitCounts"], [3])
        self.assertEqual(f["enabled"]["failureRows"], [])

    def test_sibling_blocks_reuse_name(self):
        f = self.fact("int n=0; {int dot=1; n=dot;} {int dot=2; n=n+dot;} assert n==3;")
        self.assertEqual(f["enabled"]["verdict"], "always-pass")

    def test_reset_local_on_each_iteration(self):
        f = self.fact("for(int i=0;i<3;i++){int n=0; ++n; assert n==1;}")
        self.assertEqual(f["enabled"]["visitCounts"], [3])
        self.assertEqual(f["enabled"]["failureRows"], [])

    def test_string_message_and_byte_offsets(self):
        f = self.fact(r'String mark="\n"; assert mark.length()==2 : "drawing" + mark;')
        self.assertEqual(f["enabled"]["rows"]["stopped"], [0])
        self.assertEqual(f["disabled"]["rows"]["skipped"], [0])

    def test_package_import_and_throws(self):
        f = self.fact('assert "dots".length()==4 : "row";',
                      header="package art.lesson; import java.lang.String; import java.io.IOException;",
                      throws="throws IOException")
        self.assertEqual(f["enabled"]["verdict"], "always-pass")

    def test_static_import_is_outside_scope(self):
        self.fact("assert true;", Reason.UNSUPPORTED, header="import static java.lang.Math.PI;")

    def test_qualified_constant_and_pure_helpers(self):
        f = self.fact("for(int i=0;i<3;i++){assert Canvas.fits(i);}", members="""
            private static final int WIDTH=2;
            private static int next(int x){return x+1;}
            private static boolean fits(int n){return next(n)<=Canvas.WIDTH;}
        """)
        self.assertEqual(f["enabled"]["laterFailureWitness"]["visit"], 3)

    def test_short_circuit_increment(self):
        self.fact("int n=0; assert true || ++n>0;", Reason.UNSUPPORTED)

    def test_short_circuit_assignment(self):
        self.fact("boolean ink=true; assert false && (ink=false);", Reason.UNSUPPORTED)

    def test_member_hidden_by_loop_variable(self):
        self.fact("for(int i=0;i<2;i++){assert i<Canvas.i;}", Reason.UNSUPPORTED,
                  members="private static final int i=3;")

    def test_member_hidden_by_parameter(self):
        self.fact("assert ink;", Reason.UNSUPPORTED, parameters="boolean ink",
                  members="private static final boolean ink=true;")

    def test_eight_iterations(self):
        f = self.fact("int n=0; while(n<8){n++; assert n<=8;}")
        self.assertEqual(f["enabled"]["visitCounts"], [8])
        self.assertEqual(f["disabled"]["visitCounts"], [8])

    def test_ninth_iteration_only_when_disabled(self):
        self.fact("for(int i=0;i<9;i++){assert i<1;}", Reason.EXHAUSTED)

    def test_only_one_input_exhausts_budget(self):
        self.fact("int n=0; while(ink && n<9){n++;} assert n==0;", Reason.EXHAUSTED,
                  parameters="boolean ink")

    def test_non_node_selection(self):
        d = decide("assert true;", select="asser")
        self.assertEqual(d.reason, Reason.INVALID_INPUT)
        self.assertIsNone(d.answer)
        self.assertTrue(d.diagnostics)

    def test_message_after_multibyte_comment(self):
        f = self.fact('/* brush ' + chr(0x1f58c) + ' */ String mark="o"; '
                      'assert mark.length()==2 : "drawing" + mark;')
        self.assertEqual(f["enabled"]["rows"]["stopped"], [0])
        self.assertEqual(f["disabled"]["rows"]["skipped"], [0])

    def test_plain_message(self):
        f = self.fact('String mark="o"; assert mark.length()==2 : "drawing" + mark;')
        self.assertEqual(f["enabled"]["rows"]["stopped"], [0])

    def test_ascii_comment_before_assertion(self):
        f = self.fact('/* brush */ assert false : "drawing";')
        self.assertEqual(f["enabled"]["rows"]["stopped"], [0])
