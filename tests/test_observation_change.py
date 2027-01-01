"""Paired studio observations through the review, queue and context interfaces."""

from copy import deepcopy
import json
from unittest import TestCase

from jstring.review import review
from jstring.review_context import context_json, context_pages
from jstring.review_queue import select
from tests.test_review_contract import record


_FACT = "input_influence"
_QUEUE = "observation-change"
_DFA = dict(check="dfa", alphabet="蓝", initial=0, accepting="01", transitions=[[1, 0], [0, 1]])


def _drawing(base="cobalt", accent=None, *, skip=None, params="a, b"):
    lines = [f"def sketch({params}):", f'    label = "{base}"']
    if accent is not None:
        lines.extend(["    if b:", f'        label = "{accent}"'])
    if skip:
        lines.extend([f"    if {skip}:", '        return "paper"'])
    return "\n".join([*lines, "    draw(label)", ""])


def _args(old, new, model="text", **options):
    file = "studio.py"
    return dict(before={file: old.encode()}, after={file: new.encode()},
                before_records=[record(file, old, "label")], after_records=[record(file, new, "label")],
                facts=_FACT, contract=dict(model=model, mask=1, **options), captures="X")


def _python(old, new, model="text", **options):
    return review(**_args(old, new, model, **options), align_observations=True)


def _sql(old, new, *, table="canvas", model="sql-structure", nulls="possible", gap=" "):
    file = "studio.sql"
    before = f"SELECT {old}{gap}FROM canvas;"
    after = f"SELECT {new}{gap}FROM {table};"
    contract = dict(model=model, nulls=nulls, mask=1)
    if model == "sql-structure":
        contract.update(deepcopy(_DFA))
    return review({file: before.encode()}, {file: after.encode()}, [record(file, after, new)],
                  before_records=[record(file, before, old)], facts=_FACT, contract=contract,
                  captures="X", pair_by_context=True, align_observations=True)


class ObservationChangeTest(TestCase):
    def check_queue(self, report, *, defer):
        original = deepcopy(report)
        pending, counts = select(report, _QUEUE)
        self.assertEqual(counts, dict(question=_QUEUE, pending=1, selected=int(not defer), deferred=int(defer)))
        self.assertEqual(pending, [] if defer else report["items"])
        page = json.loads(context_json(report, queue=_QUEUE))
        self.assertEqual(page["queue"], counts)
        self.assertEqual(page["observationAlignment"], report["observationAlignment"])
        self.assertEqual(len(page["items"]), len(pending))
        self.assertEqual(report, original)

    def check_delta(self, report, *, same, changed=0, added=0, removed=0, excluded=0):
        item, = report["items"]
        comparison = "changed" if changed or added or removed else "equal"
        self.assertEqual(item["observationDelta"], dict(
            complete=True, status="solved", comparison=comparison,
            rows=same + changed + added + removed + excluded, same=same, changed=changed,
            added=added, removed=removed, excluded=excluded,
        ))
        self.check_queue(report, defer=comparison == "equal")
        if comparison == "changed":
            brief, = json.loads(context_json(report, queue=_QUEUE))["items"]
            self.assertEqual(brief["observationDelta"], {
                k: v for k, v in item["observationDelta"].items() if k not in ("complete", "status")
            })

    def check_unknown(self, report):
        item, = report["items"]
        delta = item["observationDelta"]
        self.assertIs(delta["complete"], False)
        self.assertEqual(delta["comparison"], "unknown")
        self.check_queue(report, defer=False)
        brief, = json.loads(context_json(report, queue=_QUEUE))["items"]
        self.assertEqual(brief["observationDelta"], {"comparison": "unknown"})

    def test_constant_replacement_changes_text_but_not_length(self):
        before, after = _drawing("ochre"), _drawing("ivory")
        text = _python(before, after)
        self.assertEqual(text["observationAlignment"], "position")
        for side in ("before", "after"):
            self.assertEqual(text["items"][0][side]["facts"][_FACT]["comparison"], "stable")
        self.check_delta(text, same=0, changed=4)
        self.check_delta(_python(before, after, "length"), same=4)
        self.check_delta(_python(before, after, "symbol", symbol="o", minimum=1, region="leading"),
                         same=0, changed=4)

    def test_same_palette_swapped_on_unselected_input(self):
        old, new = _drawing("sand", "lime"), _drawing("lime", "sand")
        result = _python(old, new)
        for side in ("before", "after"):
            self.assertEqual(result["items"][0][side]["facts"][_FACT]["comparison"], "stable")
        self.check_delta(result, same=0, changed=4)
        self.check_delta(_python(old, _drawing("sand", "rose")), same=2, changed=2)
        self.check_delta(_python(old, old), same=4)

    def test_parameter_alignment_and_structure(self):
        old = _drawing("蓝", "灰")
        renamed = old.replace("a, b", "sun, moon").replace("if b:", "if moon:")
        self.check_delta(_python(old, renamed), same=4)
        self.check_delta(_python(old, _drawing("蓝", "墨"), "structure", **_DFA), same=4)
        self.check_unknown(_python(old, _drawing(params="a")))

    def test_arrival_counts_both_directions_and_joint_exclusion(self):
        all_rows, first, second = _drawing(), _drawing(skip="a"), _drawing(skip="b")
        self.check_delta(_python(all_rows, first), same=2, removed=2)
        self.check_delta(_python(first, all_rows), same=2, added=2)
        self.check_delta(_python(first, second), same=1, added=1, removed=1, excluded=1)
        self.check_delta(_python(first, first), same=2, excluded=2)

    def test_nullable_case_only_changes_the_unknown_input(self):
        old = "CASE WHEN warm OR NOT warm THEN '蓝' ELSE '灰' END"
        new = old.replace("灰", "蓝")
        sql = _sql(old, new)
        self.assertEqual(sql["observationAlignment"], "column")
        self.check_delta(sql, same=2, changed=1)
        self.check_delta(_sql(old, new, nulls="absent"), same=2)
        self.check_delta(_sql(old, new, model="sql-length"), same=3)
        self.check_delta(_sql(old, new, model="sql-text"), same=2, changed=1)

    def test_sql_requires_same_table_and_column_order(self):
        expr = "CASE WHEN warm AND cool THEN '蓝' ELSE '灰' END"
        for replacement in ("cool AND warm", "warm AND wet"):
            self.check_unknown(_sql(expr, expr.replace("warm AND cool", replacement)))
        self.check_unknown(_sql(expr, expr, table="palette", gap="\n"))
        unpaired = _sql(expr, expr, table="palette")
        pending, counts = select(unpaired, _QUEUE)
        self.assertEqual((counts["selected"], counts["deferred"]), (2,0))
        self.assertEqual([i["status"] for i in pending], ["unpaired","unpaired"])
        self.assertTrue(all(i["observationDelta"]["comparison"] == "unknown" for i in pending))

    def test_unsupported_or_unpaired_records_remain_pending(self):
        old = _drawing()
        self.check_unknown(_python(old, old.replace('"cobalt"', "blend(a)")))
        args = _args(old, old)
        args["before_records"] = []
        self.check_unknown(review(**args, align_observations=True))

    def test_reject_wrong_review_modes(self):
        args = _args(_drawing(), _drawing())
        for update in (dict(before_records=None), dict(after_records=None), dict(contract=None),
                       dict(facts="value", contract=None), dict(contract=dict(model="boolean", mask=1)),
                       dict(contract=dict(model="sql-boolean", mask=1, nulls="possible"))):
            with self.subTest(update=update), self.assertRaises(ValueError):
                review(**dict(args, **update), align_observations=True)
        with self.assertRaises(TypeError):
            review(**args, align_observations=1)
        ordinary = review(**args)
        self.assertNotIn("observationAlignment", ordinary)
        self.assertNotIn("observationDelta", ordinary["items"][0])
        with self.assertRaises(ValueError):
            select(ordinary, _QUEUE)

    def test_corrupt_equality_and_side_facts_stay_pending(self):
        baseline = _python(_drawing(), _drawing())
        self.check_queue(baseline, defer=True)
        for update in (dict(complete=1), dict(status="unsupported"), dict(same=True),
                       dict(rows=2, same=2), dict(changed=1), dict(added=False),
                       dict(removed=1), dict(same=3, excluded=1)):
            with self.subTest(update=update):
                edited = deepcopy(baseline)
                edited["items"][0]["observationDelta"].update(update)
                self.check_queue(edited, defer=False)
        for side in ("before", "after"):
            edited = deepcopy(baseline)
            edited["items"][0][side]["facts"][_FACT]["complete"] = False
            self.check_queue(edited, defer=False)
        forged = _python(_drawing(), _drawing(skip="a"))
        forged["items"][0]["observationDelta"] = deepcopy(baseline["items"][0]["observationDelta"])
        self.check_queue(forged, defer=False)

    def test_private_text_and_extraneous_delta_content(self):
        report = _python(_drawing("hiddenLavender"), _drawing("hiddenIndigo"))
        for output in (json.dumps(report), context_json(report, queue=_QUEUE).decode()):
            self.assertNotIn("hiddenLavender", output)
            self.assertNotIn("hiddenIndigo", output)
        report["items"][0]["observationDelta"]["extra"] = "privatePigment"
        pages = list(context_pages(report, queue=_QUEUE))
        self.assertTrue(pages)
        self.assertNotIn(b"privatePigment", b"".join(pages))
        self.assertEqual(json.loads(pages[0])["queue"]["selected"], 1)
