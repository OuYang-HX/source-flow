"""Unit-level PR reuse must be indistinguishable from fresh head queries."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from jstring.inspection import Inspector
from jstring.review import review


def compare(test, before, after, facts):
    stats = {}
    report = review(before, after, facts=facts, stats=stats, include_values=True)
    with patch("jstring.review_reuse.reuse", return_value=None):
        fresh = review(before, after, facts=facts, include_values=True)
    test.assertEqual(report, fresh)
    return report, stats


class UnitReuseTests(unittest.TestCase):
    def test_only_submit_edited_function(self):
        units = [f"def width{i}(size): return size + {i}\n".encode() for i in range(100)]
        for files in [{"view.py": b"".join(units)}, {f"tab{i}.py": u for i, u in enumerate(units)}]:
            head = {name: data.replace(b"size + 7\n", b"size + 8\n") for name, data in files.items()}
            for facts in ("parameters", "aliases", "interproc", "types", "ir", "reaching", "dominance",
                          "state", "constraints", None):
                with self.subTest(files=len(files), facts=facts):
                    solved = []
                    describe = Inspector._describe

                    def record(owner, file, node, names, *, solved=solved, describe=describe):
                        solved.append(node)
                        return describe(owner, file, node, names)

                    stats = {}
                    with patch.object(Inspector, "_describe", record):
                        report = review(files, head, facts=facts, stats=stats)
                    self.assertEqual(len(solved), 101)
                    self.assertEqual((stats["beforeEvaluated"], stats["afterEvaluated"], stats["reused"]),
                                     (100, 1, 99))
                    self.assertNotIn("stats", report)
                    self.assertNotIn("reused", report)

    def test_shift_positions_in_every_local_fact(self):
        for file, data in [
                ("layout.py", b"def gap(): return 3\ndef width(): return 22 + 7\n"),
                ("layout.js", b"function gap(){return 3;}\nfunction width(){return 22 + 7;}\n"),
                ("Layout.java", b"class Layout {\nint gap(){return 3;}\nint width(){return 22 + 7;}\n}"),
                ("layout.py", b"def gap(): return 3\ndef width(n):\n    box = {}\n    return box\n")]:
            for facts in (None, "parameters,aliases,interproc", "ir,reaching,dominance", "types"):
                with self.subTest(file=file, facts=facts):
                    head = data.replace(b"return 3", b"return 123456") if file.endswith(".py") else data.replace(
                        b"return 3", b"\nreturn 123456")
                    if file.endswith(".py"):
                        head = head.replace(b"(): return 123456", b"():\n    return 123456")
                    report, stats = compare(self, {file: data}, {file: head}, facts)
                    self.assertEqual(stats["reused"], 1)
                    stable = report["items"][1]
                    self.assertEqual(stable["after"]["line"], stable["before"]["line"] + 1)

    def test_state_and_constraint_evidence_moves_with_scalar_unit(self):
        source = (b"def gap(): return 3\ndef width(size):\n    pad = 7\n"
                  b"    if size:\n        pad = 11\n    return pad + 2\n")
        head = source.replace(b"(): return 3", b"():\n    return 123456")
        before, after = {"layout.py": source}, {"layout.py": head}
        for facts in ("state", "constraints", "state,constraints,parameters,ir"):
            with self.subTest(facts=facts):
                report, stats = compare(self, before, after, facts)
                self.assertEqual(stats["reused"], 1)
                stable = report["items"][1]
                for key in {"state", "constraints"}.intersection(facts.split(",")):
                    old = stable["before"]["facts"][key]
                    new = stable["after"]["facts"][key]
                    if key == "state":
                        self.assertEqual(new["value"], [9, 13])
                    else:
                        self.assertEqual(new["interval"], {"lower": 9, "upper": 13})
                    self.assertEqual(len(new["evidence"]), 5)
                    for a, b in zip(old["evidence"], new["evidence"], strict=True):
                        self.assertEqual(b["line"], a["line"] + 1)
                        for end in ("start", "end"):
                            self.assertEqual(b["byteOffset"][end], a["byteOffset"][end] + len(head) - len(source))
        with TemporaryDirectory() as folder:
            for facts in ("state", "constraints", "state,parameters"):
                stats = {}
                review(before, after, facts=facts, cache_dir=Path(folder), stats=stats)
                self.assertEqual((stats["cacheHits"], stats["cacheWrites"]), (0, 0))
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_state_requires_local_bindings_without_allocation_or_calls(self):
        for path, source in (
            ("view.py", b"def gap(): return 3\ndef width(): return gap()\n"),
            ("view.py", b"def gap(): return 3\ndef width(): return GLOBAL + 1\n"),
            ("view.py", b"def gap(): return 3\ndef width():\n    row = {}\n    return 2\n"),
            ("view.py", b"def gap(): return 3\ndef width():\n    caption(5)\n    return 2\n"),
            ("view.py", b"def gap(): return 3\ndef width(x=setup()): return 2\n"),
            ("view.js", b"function gap(){return 3;}\nfunction width(){let row = new Box; return 2;}"),
            ("View.java", b"class View { int gap(){return 3;} int width(){int[] row = new int[5]; return 2;} }"),
            ("view.go", b"package ui\nfunc gap() int{return 3}\nfunc width() bool{return true}"),
            ("view.go", b"package ui\nfunc gap() int{return 3}\nfunc width() *int{return nil}"),
            ("view.go", b'package ui\nfunc gap() int{return 3}\nfunc width() int{return len("label")}'),
        ):
            with self.subTest(source=source):
                head = source.replace(b"return 3", b"return 4")
                report, stats = compare(self, {path: source}, {path: head}, "state,constraints")
                self.assertFalse(report["sourceErrors"])
                self.assertEqual(stats["reused"], 0)

    def test_state_blocks_module_changes_and_new_group_members(self):
        base = {"layout.py": b"PAD = 7\ndef width(): return 5\n"}
        for after in ({"layout.py": base["layout.py"].replace(b"7", b"8")},
                      {**base, "helpers.py": b"def width(): return 8\n"}):
            _, stats = compare(self, base, after, "state,constraints")
            self.assertEqual(stats["reused"], 0)

    def test_recompute_callers_even_when_their_own_file_is_identical(self):
        files = {"layout.py": b"from metrics import gap\ndef draw(): return gap(4)\n",
                 "metrics.py": b"def gap(n): return n + 2\n",
                 "footer.py": b"def height(): return 3\n"}
        for edit in (b"return 3", b"return n + 5", b"return missing(n)"):
            head = {**files, "metrics.py": files["metrics.py"].replace(b"return n + 2", edit)}
            for facts in ("parameters", "aliases", "types", "interproc"):
                with self.subTest(facts=facts, edit=edit):
                    report, stats = compare(self, files, head, facts)
                    self.assertEqual(stats["reused"], 1)
                    caller = next(row for row in report["items"] if row["file"] == "layout.py")
                    self.assertTrue(caller["needsReview"])

    def test_revalidate_one_direct_target_but_refresh_moved_evidence(self):
        base = {"layout.py": b"from metrics import gap\ndef width(): return gap(4)\n",
                "metrics.py": b"def height(): return 8\ndef gap(n): return n + 2\n"}
        for replacement, reused in ((b"9", 2), (b"101", 1)):
            head = {**base, "metrics.py": base["metrics.py"].replace(b"8", replacement)}
            for facts in ("parameters", "interproc", "aliases"):
                with self.subTest(facts=facts, moved=reused == 1):
                    _, stats = compare(self, base, head, facts)
                    self.assertEqual(stats["reused"], reused)

    def test_unresolved_edge_or_transitive_target_is_not_a_leaf(self):
        base = {"layout.py": b"def label(): return unknownSize(3)\n"
                             b"def gap(n): return n + 2\ndef size(n): return gap(n)\n"
                             b"def width(): return size(7)\ndef height(): return 8\n"}
        head = {"layout.py": base["layout.py"].replace(b"8", b"9")}
        _, stats = compare(self, base, head, "parameters")
        self.assertEqual(stats["reused"], 2)  # gap and size, never label or width.

    def test_rebuilds_incoming_calls_for_an_unchanged_target(self):
        before = {"layout.py": b"def gap(): return 4\ndef width(): return 5\n"}
        after = {"layout.py": before["layout.py"].replace(b"return 5", b"return gap()")}
        report, stats = compare(self, before, after, None)
        target = report["items"][0]
        self.assertEqual(stats["reused"], 1)
        self.assertIn("calls-changed", target["reasons"])
        self.assertEqual(target["after"]["facts"]["calls"]["referenceCount"], 1)

    def test_ambiguous_or_changed_environment_is_not_a_reuse_proof(self):
        base = {"layout.py": b"def gap(n): return n\ndef width(): return 4\n"}
        src = base["layout.py"]
        for head in (
            {"layout.py": src.replace(b"gap", b"other")},
            {"layout.py": src.replace(b"(n)", b"(n, flag)")},
            {"layout.py": b"gap = 1\n" + src},
            {"layout.py": src + b"def gap(n): return 2\n"},
            {"layout.py": src.replace(b"(n)", b"(")},
            {**base, "other.py": b"def gap(n): return n + 1\n"},
        ):
            with self.subTest(head=head):
                _, stats = compare(self, base, head, "parameters")
                self.assertEqual(stats["reused"], 0)
        source = b"class View { int gap(int n){return n;} int gap(){return 3;} }"
        _, stats = compare(self, {"View.java": source}, {"View.java": source.replace(b"3", b"5")}, "types")
        self.assertEqual(stats["reused"], 0)

    def test_custom_type_evidence_in_another_file(self):
        base = {"Panel.java": b"class Panel { Size width(Size x){return x;} }",
                "Size.java": b"class Size { int gap(){return 1;} }"}
        head = {**base, "Size.java": base["Size.java"].replace(b"1", b"55")}
        _, stats = compare(self, base, head, "types")
        self.assertEqual(stats["reused"], 0)
