"""Compare two argument positions at a single drawing call."""

from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_queue import select
from tests.test_review_contract import record


FACT = "object_sharing"
OPTIONS = dict(selection="argument", originArgument=0, argument=1)
CALL = "emit(first,second)"


def drawings(same):
    def other(literal):
        return "first" if same else literal

    yield "py", f"def draw():\n    first = [1,2]\n    second = {other('[1,2]')}\n    {CALL}\n"
    yield "java", ("class Page { static void draw() { int[] first = new int[]{1,2}; "
                   f"int[] second = {other('new int[]{1,2}')}; {CALL}; }} }}")
    yield "go", ("package page\nfunc draw() {\n    first := []int{1,2}\n"
                 f"    second := {other('[]int{1,2}')}\n    {CALL}\n}}\n")
    for ext in ("js", "ts", "tsx", "ets"):
        kind = "" if ext == "js" else ": number[]"
        yield ext, (f"function draw() {{ let first{kind} = [1,2]; "
                    f"let second{kind} = {other('[1,2]')}; {CALL}; }}")
    for ext in ("c", "cpp"):
        second = "int *second = first;" if same else "int second[2] = {1,2};"
        yield ext, "void draw(void) { int first[2] = {1,2}; " + second + " " + CALL + "; }"


def ask(path, source, options=OPTIONS, call=CALL):
    start = source.encode().index(call.encode())
    req = Request(path, start, start + len(call.encode()), FACT, options)
    return Inspector({path: source}).decide(req)


class SharingArguments(TestCase):
    def test_equal_contents_do_not_determine_identity(self):
        for same in (True, False):
            for ext, src in drawings(same):
                with self.subTest(ext=ext, same=same):
                    f = ask("Page." + ext, src).answer["facts"][FACT]
                    self.assertEqual(f["relation"], "same" if same else "separate")
                    self.assertEqual(f["comparison"], "present" if same else "absent")

    def test_nested_shared_row_and_reversed_positions(self):
        src = ("def draw():\n    row = [1,2]\n    first = [row]\n"
               "    second = [row]\n    spare = [[1,2]]\n    emit(spare,first,second)\n")
        for left, right, expected in ((0, 1, "separate"), (1, 2, "nested"), (2, 1, "nested")):
            opts = dict(OPTIONS, originArgument=left, argument=right)
            f = ask("Page.py", src, opts, "emit(spare,first,second)").answer["facts"][FACT]
            self.assertEqual(f["relation"], expected)

    def test_invalid_contract_and_unresolved_origin(self):
        src = "def draw():\n    first = mix()\n    second = [2]\n    " + CALL
        for change in (dict(originArgument=True), dict(originArgument=-1),
                       dict(origin="first"), dict(selection="return")):
            with self.subTest(change=change):
                result = ask("Page.py", src, dict(OPTIONS, **change))
                self.assertEqual(result.reason.value, "invalid_input")
        self.assertEqual(ask("Page.py", src).reason.value, "unsupported")

    def test_paired_queue_checks_both_sides_and_each_drawing(self):
        path = "Page.py"

        def snapshot(values):
            src = "".join(f"def {name}():\n    first = [1]\n    second = {value}\n    {CALL}\n"
                          for name, value in values.items())
            rows = [record(path, src, CALL, name, start=src.index(CALL, src.index("def " + name)))
                    for name in values]
            return {path: src.encode()}, rows

        old, before = snapshot(dict(ink="first", chalk="[2]", paper="[3]", wash="[4]"))
        new, after = snapshot(dict(ink="[1]", chalk="first", paper="[5]", wash="blend()"))
        report = review(old, new, after, before_records=before, whole_match=True,
                        facts=FACT, contract=OPTIONS)
        retained, _ = select(report, "object-sharing")
        self.assertCountEqual([item["ruleId"] for item in retained], ["ink", "chalk", "wash"])

    def test_native_checked_offsets_and_tampering(self):
        from copy import deepcopy
        from jstring.shape_schema import digest
        src = "void draw(void){ int a[2]={1,2}; int b[2]={1,2}; emit(&a[1],b); }"
        path = "brush.c"
        call = "emit(&a[1],b)"
        data = review(None,{path:src.encode()},[record(path,src,call)],whole_match=True,
                      facts=FACT,contract=OPTIONS)
        self.assertFalse(select(data,"object-sharing")[0])
        self.assertEqual(data["items"][0]["after"]["facts"][FACT]["offsets"],[1,0])
        for change in (dict(originArgument=1),dict(originArgument=False),dict(argumentCount=3),
                       dict(offsets=[0,0]),dict(originBinding=None)):
            altered = deepcopy(data)
            f = altered["items"][0]["after"]["facts"][FACT]
            f.update(change)
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(altered,"object-sharing")[0])

    def test_multi_question_java_scan(self):
        import json
        import os
        import shutil
        from examples import brush_roles as demo
        from jstring.review_plan import context_pages

        def point(src):
            return [record(demo.FILE,src.decode(),"emit(brush, backup, canvas)","draw-strips")]
        result = demo.compare(point(demo.BEFORE),point(demo.AFTER))
        pages = [json.loads(p) for p in context_pages(result)]
        self.assertEqual([len(p["context"]["items"]) for p in pages],[0,1])
        fact = pages[1]["context"]["items"][0]["after"]["facts"][FACT]
        self.assertEqual((fact["originArgument"],fact["argument"],fact["relation"]),(0,2,"same"))
        if shutil.which(os.environ.get("AST_GREP","ast-grep")):
            self.assertEqual(demo.run(),result)
