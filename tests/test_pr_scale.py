"""Independent checks of the PR-scale registration and its grading controls."""

from collections import Counter
import json
from unittest import TestCase

from evaluation.quality import pr_scale as p


def _loc(span):
    return dict(start=span[0], end=span[1])


def _mock(packet, key):
    old, new, changed = p._sides(packet, key)
    items = []
    for truth in p.expected(packet, key):

        def side(sources, value):
            location = truth["span"]
            file = truth["file"]
            steps = [dict(file=file, line=truth["line"], byteOffset=_loc(location))]
            if truth["origin"]:
                source = truth["origin"]
                start = sources[source].index(('"' + value[0] + '"').encode())
                steps.append(
                    dict(
                        file=source,
                        line=1 + sources[source][:start].count(b"\n"),
                        byteOffset=_loc([start, start + 5]),
                    )
                )
            return dict(
                language=truth["language"],
                line=truth["line"],
                byteOffset=_loc(location),
                matchByteOffset=_loc(truth["match"]),
                explanation=dict(steps=steps, truncated=False),
                values=[value] if value else [],
                kind="constant" if value else "unknown",
                reason=None if value else "open",
            )

        review = truth["status"] != "unchanged"
        items.append(
            dict(
                file=truth["file"],
                ruleId=truth["rule"],
                capture="TITLE",
                before=side(old, truth["prior"]),
                after=side(new, truth["current"]),
                status=truth["status"],
                needsReview=review,
                reasons=["check"] if review else [],
            )
        )
    keep = [r for r in items if r["needsReview"]]
    report = dict(
        schemaVersion=1,
        mode="paired",
        changedFiles=changed,
        sourceErrors=[],
        mappingLimited=[],
        summary=dict(total=len(items), needsReview=len(keep), byStatus=Counter(r["status"] for r in items)),
        items=items,
    )
    return dict(
        report=report,
        pages=[json.dumps(dict(items=keep, offset=0, omitted=0))],
        stats=dict(beforeEvaluated=36, afterEvaluated=12 if changed else 0, reused=24 if changed else 36),
    )


class PRScaleTests(TestCase):
    def test_cells(self):
        manifest = p.manifest()
        self.assertEqual(len(manifest["cells"]), 21)
        for key, item in manifest["cells"].items():
            self.assertEqual(item["bytes"], item["headBytes"])
            self.assertEqual(sum(item["counts"].values()), 36)
            self.assertEqual(item["counts"]["unresolved"], 6)
            self.assertEqual(item["counts"].get("impacted", 0), 4 if "/called-" in key else 0)

    def test_site_bytes_and_duplicate_expressions(self):
        packet = p.inputs()
        records = []
        for entry in packet["positions"]:

            def capture(span):
                x, y = span
                text = packet["sources"][entry["file"]].encode()[x:y].decode()
                return dict(text=text, range=dict(byteOffset=_loc(span)))

            raw = capture(entry["match"])
            title = capture(entry["span"])
            self.assertEqual(raw["text"], "caption(" + title["text"] + ")")
            records.append(
                dict(
                    raw,
                    file=entry["file"],
                    ruleId=entry["rule"],
                    language=entry["language"],
                    metaVariables=dict(single=dict(TITLE=title)),
                )
            )
        p._check_scan(packet, "10/called-py", records[::-1])
        with self.assertRaises(ValueError):
            p._check_scan(packet, "10/same", records[:-1])

    def test_edited_file_cannot_be_caller(self):
        packet = p.inputs()
        callers = {r["file"] for r in packet["positions"]}
        for key in p.CELLS:
            a, b, changed = p._sides(packet, key, True)
            self.assertFalse(callers.intersection(changed))
            self.assertEqual(changed, [k for k in a if a[k] != b[k]])

    def test_order_and_quantiles(self):
        order = [cell for cell in p.schedule() if cell[0] >= 0]
        self.assertEqual(len(order), 882)
        for key in p.CELLS:
            counts = Counter(i % 21 for i, (_, k, _) in enumerate(order) if k == key)
            self.assertEqual(counts, dict.fromkeys(range(21), 2))
        self.assertEqual(p._q(list(range(1, 43)))["p95"], 40)

    def test_roles_and_retention(self):
        packet = p.inputs()
        for key in ("10/called-py", "100/other-ts", "500/called-java"):
            score = p.audit(packet, key, "paired", _mock(packet, key))
            self.assertFalse(score["issues"])
            self.assertEqual(score["counts"]["exactFullyChecked"], 30)
            self.assertEqual(score["counts"]["guarded"], 6)

    def test_mistakes_never_cancel_each_other(self):
        key = "10/called-py"
        packet = p.inputs()
        body = _mock(packet, key)
        affected = next(r for r in body["report"]["items"] if r["status"] == "impacted")
        stable = next(r for r in body["report"]["items"] if r["status"] == "unchanged")
        affected.update(needsReview=False, status="unchanged", reasons=[])
        stable.update(needsReview=True, status="impacted", reasons=["mistake"])
        score = p.audit(packet, key, "paired", body)
        self.assertEqual(score["counts"]["affectedDropped"], 1)
        self.assertEqual(score["counts"]["falseImpact"], 1)
        self.assertIn("wrong context retention", score["issues"])

    def test_missing_origin(self):
        packet = p.inputs()
        key = "10/same"
        body = _mock(packet, key)
        body["report"]["items"][0]["after"]["explanation"]["steps"].pop()
        score = p.audit(packet, key, "paired", body)
        self.assertEqual(score["counts"]["sourceGaps"], 1)
        self.assertEqual(score["counts"]["exactStatus"], 30)
        self.assertEqual(score["counts"]["exactFullyChecked"], 29)
