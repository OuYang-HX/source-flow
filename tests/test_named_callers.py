"""A spelling narrows the search. It cannot prove a call or drop an opaque site."""
from dataclasses import replace
import json
from unittest import TestCase
from unittest.mock import patch

from jstring import Inspector, Reason
from jstring import named_callers as index
from jstring.callers import Callers
from jstring.direct_calls import IndexLimit
from jstring.review import review
from jstring.review_context import context_json
from tests.test_component_returns import examples, task
from tests.test_direct_names import BASIC, MODEL, named
from tests.test_local_components import rows
from tests.test_review_contract import record


def by_name(request):
    return replace(request, contract=dict(request.contract, callerIndex="by-name"))


def comparable(result):
    data = result.to_dict()
    graph = data["answer"]["facts"]["argument_sources"]
    graph.pop("callerSearch", None)
    graph.pop("callerIndex", None)
    graph.pop("unresolvedSites")
    return data


class NamedCallers(TestCase):
    def test_same_preorder_for_ten_grammars(self):
        for ext, code in examples().items():
            with self.subTest(language=ext):
                view, req = task(code.replace("x,7", "7,x"), ext)
                prior = replace(req, contract=MODEL)
                reference = view.decide(prior)
                self.assertEqual(reference.reason, Reason.SOLVED, reference.diagnostics)
                self.assertTrue(rows(reference)["indexUsed"])
                root = view.evaluator.root_of(req.file)
                lang = view.evaluator.language_of(req.file)
                walked, _ = index._scan(lang, root, True)
                matched, _ = index._scan(lang, root, False)
                self.assertEqual((walked, len(matched)), (matched, 1))
                with patch.object(index, "_SMALL", 0):
                    choice = view.decide(by_name(prior))
                self.assertEqual(comparable(choice), comparable(reference))
                self.assertIsNone(rows(choice)["unresolvedSites"])
                self.assertEqual(rows(choice)["callerSearch"], dict(sites=1, candidates=0, names=1))

    def test_same_proof_when_other_names_dominate(self):
        src = BASIC + "".join(f"def extra{i}(): return unused({i})\n" for i in range(150))
        req = named(src)
        reference = Inspector({"a.py": src}).decide(req)
        view = Inspector({"a.py": src})
        resolver = view._ensure_callers().resolver
        view._ensure_callers().max_calls = 1
        with patch.object(resolver, "resolve", wraps=resolver.resolve) as lookup:
            quick = view.decide(by_name(req))
            self.assertEqual(quick.reason, Reason.SOLVED)
            self.assertEqual(rows(quick)["callerSearch"], dict(sites=153, candidates=1, names=1))
            self.assertEqual({c.args[1].text for c in lookup.call_args_list}, {b"mix(t)", b"draw(42)"})
        self.assertEqual(comparable(quick), comparable(reference))
        self.assertEqual(view.decide(req).reason, Reason.EXHAUSTED)
        self.assertEqual(view.decide(by_name(req)), quick)
        reverse = Inspector({"a.py": src})
        reverse._ensure_callers().max_calls = 1
        self.assertEqual(reverse.decide(req).reason, Reason.EXHAUSTED)
        self.assertEqual(reverse.decide(by_name(req)), quick)

    def test_safe_group_selection_and_invalidation(self):
        req = by_name(named(BASIC))
        view = Inspector({"a.py": BASIC, "bad.java": "class X {"})
        with patch.object(index, "_build", wraps=index._build) as build:
            first = view.decide(req)
            self.assertEqual(rows(first)["comparison"], "literal-only")
            self.assertEqual(view.decide(req), first)
            self.assertEqual(build.call_count, 1)
            second = view.updated({"a.py": BASIC.replace("42", "size").replace("start()", "start(size)")})
            self.assertEqual(rows(second.decide(req))["comparison"], "parameter-component")
            self.assertEqual(build.call_count, 2)
        self.assertEqual(view.decide(req), first)
        failed = view.updated({"a.py": BASIC, "bad.py": "def f(:\n"})
        self.assertEqual(failed.decide(req).reason, Reason.UNSUPPORTED)

    def test_aliases_do_not_hide_incoming_declarations(self):
        for path, source, other, driver in (
            ("ink.py", "def paint(x): return mark(x)\n", "file.py",
             "from ink import paint as stroke\ndef draw(): return stroke(8)\n"),
            ("ink.js", "export function paint(x){return mark(x);}", "file.js",
             "import {paint as stroke} from './ink.js'; function draw(){return stroke(8);}"),
            ("ink.js", "export function paint(x){return mark(x);} export default paint;", "file.js",
             "import stroke from './ink.js'; function draw(){return stroke(8);}"),
        ):
            for threshold in (0, 768):
                with self.subTest(source=source, threshold=threshold), patch.object(index, "_SMALL", threshold):
                    view = Inspector({path: source, other: driver})
                    call = named(source, "mark(x)", file=path)
                    base = replace(call, start=call.start + len(b"mark("), end=call.end - 1)
                    self.assertEqual(source.encode()[base.start:base.end], b"x")
                    actual = view.decide(by_name(base))
                    self.assertEqual(actual.reason, Reason.SOLVED, actual.diagnostics)
                    self.assertEqual(rows(actual)["comparison"], "literal-only")
                    self.assertEqual(rows(actual)["invocations"], 1)
                    self.assertEqual(comparable(actual), comparable(view.decide(base)))
                    bad = view.updated({path: source, other: driver.replace("stroke(8)", "stroke()")})
                    self.assertEqual(bad.decide(by_name(base)).reason, Reason.UNSUPPORTED)

    def test_imports_only_reserve_local_calls_and_namespace_members(self):
        source = "function paint(x){return mark(x);} export {paint as stroke};"
        for binding, call in (("{stroke}", "stroke"), ("* as ink", "ink.stroke")):
            driver = (f"import {binding} from './ink.js'; function draw(){{return {call}(8);}}"
                      "function preview(){return canvas.stroke();}")
            for threshold in (0, 768):
                with self.subTest(binding=binding, threshold=threshold), patch.object(index, "_SMALL", threshold):
                    view = Inspector({"ink.js": source, "file.js": driver})
                    view._ensure_callers().max_calls = 1
                    call = named(source, "mark(x)", file="ink.js")
                    req = by_name(replace(call, start=call.start + len(b"mark("), end=call.end - 1))
                    self.assertEqual(source.encode()[req.start:req.end], b"x")
                    answer = view.decide(req)
                    self.assertEqual(answer.reason, Reason.SOLVED, answer.diagnostics)
                    self.assertEqual(rows(answer)["invocations"], 1)
                    self.assertEqual(rows(answer)["callerSearch"], dict(sites=3, candidates=1, names=1))
                    broken = view.updated({"ink.js": source, "file.js": driver.replace("(8)", "()")})
                    self.assertEqual(broken.decide(req).reason, Reason.UNSUPPORTED)

    def test_python_reexport_and_local_calls_keep_file_order(self):
        source = "def paint(x): return mark(x)\ndef local(): return paint(2)\n"
        view = Inspector({"z.py": "import bridge\ndef last(): return bridge.stroke(3)\n",
                          "ink.py": source, "bridge.py": "from ink import paint as stroke\n",
                          "a.py": "from bridge import stroke\ndef first(): return stroke(1)\n"})
        req = named(source, "x", file="ink.py")
        with patch.object(index, "_SMALL", 0):
            actual = view.decide(by_name(req))
        self.assertEqual(actual.reason, Reason.SOLVED, actual.diagnostics)
        self.assertEqual(rows(actual)["invocations"], 3)
        self.assertEqual(comparable(actual), comparable(view.decide(req)))

    def test_candidates_are_checked_even_after_an_exact_binding(self):
        for suffix in ("draw()", "draw(1, 2)", "obj.draw(5)", "array[0](4)", "ｄｒａｗ()"):
            code = BASIC + f"def other(): return {suffix}\n"
            with self.subTest(suffix=suffix):
                answer = Inspector({"a.py": code}).decide(by_name(named(code)))
                self.assertEqual(answer.reason, Reason.UNSUPPORTED)
                self.assertFalse(rows(answer)["nodes"])
        js = ("function draw(t){return mark(t+1);} function start(){return draw(1);} "
              "function other(){return dr\\u0061w(1,2);}")
        answer = Inspector({"a.js": js}).decide(by_name(named(js, "t+1", file="a.js")))
        self.assertEqual(answer.reason, Reason.UNSUPPORTED)

    def test_budgets_and_partial_cursor_are_not_a_proof(self):
        src = BASIC + "def board(): return draw(11)\n"
        for attr, top in (("max_files", 0), ("max_nodes", 3), ("max_calls", 1), ("max_edges", 1)):
            with self.subTest(limit=attr):
                view = Inspector({"a.py": src})
                setattr(view._ensure_callers(), attr, top)
                result = view.decide(by_name(named(src)))
                self.assertEqual(result.reason, Reason.EXHAUSTED)
                self.assertFalse(rows(result)["nodes"])
        with patch.object(index, "_SMALL", 0), patch.object(index, "QueryCursor") as cursor:
            cursor.return_value.did_exceed_match_limit = True
            cursor.return_value.captures.return_value = {}
            view = Inspector({"a.py": BASIC})
            for _ in range(2):
                self.assertEqual(view.decide(by_name(named(BASIC))).reason, Reason.EXHAUSTED)
            cursor.assert_called_once()
        with patch.object(index, "_MAX_SITES", 1):
            result = Inspector({"a.py": BASIC}).decide(by_name(named(BASIC)))
            self.assertEqual(result.reason, Reason.EXHAUSTED)

    def test_cumulative_candidate_bound_across_names(self):
        src = "def draw(x): return stamp(x)\ndef board(t): return draw(t)\ndef sheet(): return board(3)\n"
        req = by_name(named(src, "x"))
        view = Inspector({"a.py": src})
        view._ensure_callers().max_calls = 1
        self.assertEqual(view.decide(req).reason, Reason.EXHAUSTED)
        success = Inspector({"a.py": src}).decide(req)
        self.assertEqual(rows(success)["callerSearch"], dict(sites=3, candidates=2, names=2))
        self.assertEqual(rows(success)["invocations"], 2)
        with patch.object(view._ensure_callers().resolver, "resolve", side_effect=IndexLimit()):
            self.assertEqual(view.decide(req).reason, Reason.EXHAUSTED)
        with patch.object(view._ensure_callers().resolver, "resolve", side_effect=TypeError("bug")):
            with self.assertRaisesRegex(TypeError, "bug"):
                view.decide(req)

    def test_pure_local_cost_and_contract_shape(self):
        code = "def line(): return mark(24)\n"
        view = Inspector({"a.py": code})
        req = by_name(named(code, "24"))
        with patch.object(index, "_build", side_effect=AssertionError), patch.object(
                Callers, "index", side_effect=AssertionError):
            answer = rows(view.decide(req))
        self.assertFalse(answer["indexUsed"])
        self.assertEqual(answer["callerSearch"], dict(sites=None, candidates=0, names=0))
        for option in (dict(MODEL, callerIndex="complete"), dict(boundary="snapshot", returns="expressions",
                                                                 callerIndex="by-name"),
                       dict(boundary="function", callerIndex="by-name"), dict(MODEL, callerIndex=True)):
            self.assertEqual(view.decide(replace(req, contract=option)).reason, Reason.INVALID_INPUT)

    def test_model_context_contains_counts_without_global_inferences(self):
        records = [record("a.py", BASIC, "mix(t)")]
        data = {"a.py": BASIC.encode()}
        r = review(data, data, records, captures="X", before_records=records, facts="argument_sources",
                   contract=dict(MODEL, selection="argument", callerIndex="by-name"))
        page = json.loads(context_json(r))
        self.assertEqual(r["summary"]["needsReview"], 1)
        for side in ("before", "after"):
            g = page["items"][0][side]["facts"]["argument_sources"]
            self.assertEqual(g["callerIndex"], "by-name")
            self.assertEqual(g["callerSearch"], dict(sites=3, candidates=1, names=1))
            self.assertIsNone(g["unresolvedSites"])
