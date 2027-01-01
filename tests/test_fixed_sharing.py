"""Fixed drawing strips passed by value or reference."""
from unittest import TestCase

from tests.test_sharing_arguments import FACT, OPTIONS, ask


RUST = "fn draw(){ let mut a=[1,2]; "
GO = "package paint\nfunc draw(){ a:=[2]int{1,2}; "
NAMED = dict(selection="argument", origin="a", argument=0)
RETURN = dict(selection="return", origin="a")


class FixedSharing(TestCase):
    def check(self, prefix, selection, relation, options=NAMED):
        path = "paint.go" if prefix.startswith("package") else "paint.rs"
        source = prefix + selection + (" }" if selection.endswith(";") else "; }")
        with self.subTest(source=source):
            result = ask(path, source, options, selection)
            if relation == "unknown":
                self.assertEqual(result.reason.value, "unsupported")
                return
            fact = result.answer["facts"][FACT]
            self.assertEqual(fact["relation"], relation)
            self.assertEqual(fact["comparison"], "present" if relation == "same" else "absent")

    def test_array_value_is_a_copy(self):
        for prefix in (RUST, GO):
            self.check(prefix, "emit(a)", "separate")
            self.check(prefix, "emit(&a)", "same")
        self.check(RUST, "emit(&mut a)", "same")

    def test_references_to_copied_storage(self):
        self.check(RUST + "let mut b=a; ", "emit(&mut b)", "separate")
        self.check(GO + "b:=a; ", "emit(&b)", "separate")

    def test_named_pointer_or_borrow(self):
        self.check(RUST + "let p=&mut a; ", "emit(p)", "same")
        self.check(GO + "p:=&a; ", "emit(p)", "same")

    def test_compare_two_arguments(self):
        for prefix in (RUST, GO):
            self.check(prefix, "emit(&a,&a)", "same", OPTIONS)
            self.check(prefix, "emit(a,a)", "separate", OPTIONS)
        self.check(RUST + "let mut b=a; ", "emit(&mut a,&mut b)", "separate", OPTIONS)
        self.check(GO + "b:=a; ", "emit(&a,&b)", "separate", OPTIONS)

    def test_return_pointer_or_value(self):
        self.check(GO.replace("draw()", "draw() *[2]int "), "return &a", "same", RETURN)
        self.check(RUST.replace("draw()", "draw() -> [i32; 2] "), "return a;", "separate", RETURN)

    def test_go_slice_keeps_shared_storage(self):
        self.check(GO.replace("[2]int", "[]int") + "b:=a; ", "emit(a,b)", "same", OPTIONS)

    def test_conflicting_borrows_and_unresolved_edits(self):
        self.check(RUST, "emit(&mut a,&mut a)", "unknown", OPTIONS)
        for prefix in (RUST, GO):
            self.check(prefix, "emit(&missing)", "unknown")
            self.check(prefix + "a[i]=3; ", "emit(&a)", "unknown")
            self.check(prefix + "tint(&a); ", "emit(&a)", "unknown")

    def test_views_and_value_assignment_keep_backing_identity(self):
        self.check(GO, "emit(a[:])", "same")
        self.check(GO + "b:=a; view:=b[:]; b=a; ", "emit(view)", "separate")
        self.check(GO + "b:=a; p:=&a; a=b; ", "emit(p)", "same")
        self.check(GO + "b:=a; p:=&a; p=&b; ", "emit(p)", "separate")
        self.check(RUST + "let mut b=a; b[1]=5; a=b; ", "emit(&a)", "same")

    def test_invalid_array_transfer_is_unknown(self):
        for prefix,stmt in ((RUST,"let a=[2,3]; "), (RUST,"let p=&a; p[0]=4; "),
                            (GO,"b:=[3]int{1,2,3}; a=b; "), (GO,"a[3]=1; ")):
            self.check(prefix+stmt, "emit(a)", "unknown")
        self.check(RUST.replace("mut ",""), "emit(&mut a)", "unknown")
        self.check(RUST.replace("draw()", "draw() -> [i32; 4] "), "return a;", "unknown", RETURN)
        self.check(GO.replace("draw()", "draw() [2]int "), "return &a", "unknown", RETURN)

    def test_deferred_proof_replays_the_argument_mode(self):
        from copy import deepcopy
        from jstring.review import review
        from jstring.review_queue import select
        from jstring.shape_schema import digest
        from tests.test_review_contract import record
        path = "brush.rs"
        src = RUST+"emit(a); }"
        report = review(None,{path:src.encode()},[record(path,src,"emit(a)")],
                        whole_match=True,facts=FACT,contract=NAMED)
        self.assertFalse(select(report,"object-sharing")[0])
        for edit in ("delivery","argument","allocation"):
            data = deepcopy(report)
            f = data["items"][0]["after"]["facts"][FACT]
            if edit=="delivery":
                f["delivery"] = "exclusive"
            elif edit=="argument":
                f["storageTrace"]["arguments"][0]["source"]["mode"] = "exclusive"
            else:
                f["storageTrace"]["steps"][0]["extent"] = 4
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(data,"object-sharing")[0])
