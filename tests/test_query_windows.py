"""Exercise Java index scope and analysis windows without running any input."""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path, PurePath
import unittest
from unittest.mock import patch

from jstring import Evaluator, Inspector
from jstring.cli import main
from jstring.direct_calls import DirectCalls, IndexLimit
from jstring.git_snapshot import validate_path
from jstring.languages import _suffix
from jstring.review import review
from jstring.review_cache import _snapshot


FILES = {"Draw.java": b"package shapes; class Draw { int draw(){return Ink.size(5);} }",
         "Ink.java": b"package shapes; class Ink { static int size(int n){return n+2;} }"}
START = FILES["Draw.java"].index(b"Ink.size(5)")
SPAN = (START, START + len(b"Ink.size(5)"))


def fact(view):
    return view.at("Draw.java", *SPAN, facts="state")["facts"]["state"]


def record(file, data, name):
    p = data.index(name)
    return dict(file=file, text=name.decode(), range=dict(byteOffset=dict(start=p,end=p+len(name))))


class DeclarationIndex(unittest.TestCase):
    def test_picker_and_snapshot_changes(self):
        v = Inspector(FILES, java_index="declarations")
        self.assertEqual(fact(v),fact(Inspector(FILES)))
        self.assertEqual(fact(v)["value"],7)
        first = v.evaluator.java_symbols
        updated = v.updated(dict(FILES, **{"Ink.java": FILES["Ink.java"].replace(b"+2",b"+4")}))
        self.assertEqual(updated.evaluator.java_index,"declarations")
        self.assertIsNot(updated.evaluator.java_symbols, first)
        self.assertEqual(fact(updated)["value"],9)
        self.assertEqual(fact(v)["value"],7)
        self.assertFalse(fact(updated.updated({"Draw.java":FILES["Draw.java"]}))["complete"])

    def test_all_competitors_are_considered(self):
        dup = dict(FILES, **{"more/Ink.java":FILES["Ink.java"]})
        for v in (dup,dict(reversed(dup.items()))):
            data = fact(Inspector(v, java_index="declarations"))
            self.assertFalse(data["complete"])
            self.assertNotIn("value",data)

    def test_budget_counts_names_not_only_unique_keys(self):
        ev = Evaluator(FILES, java_index="declarations")
        index = ev.java_symbols
        self.assertEqual(index.declaration_cost,6)  # Two files, two classes, two methods.
        more = FILES["Ink.java"].replace(b"static int",b"int x, y; static int size(){return 1;} static int")
        self.assertEqual(ev.updated(dict(FILES, **{"Ink.java":more})).java_symbols.declaration_cost,9)
        site = ev.exact_node("Draw.java",*SPAN)
        low = DirectCalls(ev,max_nodes=5)
        for _ in range(2):
            with self.assertRaisesRegex(IndexLimit,"index limit"):
                low.resolve("Draw.java",site)
        ready = DirectCalls(ev,max_nodes=6)
        self.assertEqual(ready.resolve("Draw.java",site).file,"Ink.java")
        self.assertIs(ready._locations,index.locations)

    def test_explicit_support_files_and_precise_stop(self):
        sources = {**FILES, **{f"Empty{n}.java":b"" for n in range(4095)}}
        limited = Inspector(sources)
        for _ in range(2):
            data = fact(limited)
            self.assertFalse(data["complete"])
            self.assertIn("direct call index limit exceeded",data["reasons"])
            self.assertIn("call-index-limit", {s["role"] for s in data["evidence"]})
        large = Inspector(sources,java_index="declarations")
        self.assertEqual(fact(large),fact(Inspector(FILES)))
        self.assertEqual(len(large.evaluator.java_symbols.locations),len(sources))

    def test_other_families_keep_node_limit(self):
        ev = Evaluator({"draw.py":b"def size(x): return x+2\nsize(2)"},java_index="declarations")
        start = ev._data["draw.py"].index(b"size(2)")
        node = ev.exact_node("draw.py",start,start+7)
        resolver = DirectCalls(ev,max_nodes=1)
        with self.assertRaises(IndexLimit):
            resolver.resolve("draw.py",node)
        self.assertIsNone(resolver._groups["python"])

    def test_missing_and_malformed_siblings_remain_visible(self):
        sources = dict(FILES, **{"Spare.java": b"class Spare {"})
        view = Inspector(sources,java_index="declarations")
        self.assertIsNotNone(view.evaluator.source_error("Spare.java"))
        self.assertFalse(fact(view)["complete"])

    def test_separate_disk_cache_and_validation(self):
        old = Evaluator(FILES)
        new = Evaluator(FILES,java_index="declarations")
        self.assertNotEqual(_snapshot(old,FILES,()),_snapshot(new,FILES,()))
        self.assertNotIn("_java",new.__dict__)
        self.assertIs(Inspector(new).evaluator,new)
        with self.assertRaisesRegex(ValueError,"already set"):
            Inspector(new,java_index="syntax")
        for mode in ([],False,"declaration","",1):
            with self.assertRaisesRegex(ValueError,"java_index"):
                Inspector(FILES,java_index=mode)

    def test_function_review_and_cache_reuse(self):
        changed = dict(FILES, **{"Ink.java":FILES["Ink.java"].replace(b"+2",b"+3")})
        result = review(FILES,changed,facts="state",java_index="declarations")
        self.assertEqual(result,review(FILES,changed,facts="state"))
        self.assertEqual(result["summary"]["byStatus"],{"impacted":1,"changed":1})


class Windows(unittest.TestCase):
    def test_detached_controls_and_file_scope(self):
        item = record("Draw.java",FILES["Draw.java"],b"Ink.size(5)")
        view = Inspector(FILES,java_index="declarations")
        def source():
            for i in range(97):
                yield dict(item,ordinal=i,file="missing.java" if i%9==0 else item["file"])
        correct = list(view.annotate(source()))
        for width in (1,5,32,47,2048):
            self.assertEqual(list(view.annotate(source(),window=width)),correct)
        self.assertIn("error",correct[0]["analysis"])
        self.assertEqual(correct[-1]["analysis"]["facts"]["state"]["value"],7)

    def test_windows_can_outlive_one_analysis_cache(self):
        rows = []
        data = bytearray()
        for i in range(2061):
            literal = str(i).encode()
            data.extend(b"def draw"+literal+b"(): return ")
            start = len(data)
            rows.append(dict(text=str(i), file="d.py",
                             range={"byteOffset":{"start":start,"end":start+len(literal)}}))
            data.extend(literal+b"\n")
        view = Inspector({"d.py":bytes(data)})
        result = list(view.annotate(rows,facts="syntax",window=255))
        self.assertEqual(len(result),len(rows))
        self.assertTrue(all(r["analysis"]["facts"]["syntax"]["complete"] for r in result))
        self.assertEqual(len(view._unit.units),0)
        self.assertEqual(list(view.annotate(reversed(rows),facts="syntax",window=255)),result[::-1])

    def test_invalid_window_does_not_start_consuming_input(self):
        def unseen():
            self.fail("consumed stream")
            yield {}
        for limit in (True,False,0,-1,2049,1.0,"32"):
            with self.assertRaisesRegex(ValueError,"window"):
                next(Inspector(FILES).annotate(unseen(),window=limit))

    def test_cli_options_match_existing_records(self):
        root = Path(__file__).resolve().parents[1]
        folder = root/"examples"/"dataflow"
        packet = (folder/"matches.ndjson").read_text(encoding="utf8")
        rows = []
        for line in packet.splitlines():
            row = json.loads(line)
            row["file"] = str(root/row["file"])
            rows.append(row)
        def call(args):
            dst = io.StringIO()
            with patch("sys.stdin",io.StringIO(json.dumps(rows))), redirect_stdout(dst), redirect_stderr(io.StringIO()):
                main(["annotate","--capture","WIDTH","--facts","state,constraints",*args,
                      str(folder/"Panel.java"),str(folder/"Layout.java")])
            return [json.loads(line) for line in dst.getvalue().splitlines()]
        standard = call([])
        self.assertEqual([v["analysis"]["facts"]["state"].get("value") for v in standard],[4,7,3,None])
        self.assertEqual(standard,call(["--window","2","--java-index","declarations"]))
        with self.assertRaises(SystemExit):
            call(["--window","-2"])


class FileMetadata(unittest.TestCase):
    def test_control_bytes_and_non_ascii(self):
        for ch in (*range(32),127):
            with self.assertRaises(ValueError):
                validate_path(f"src/ink{chr(ch)}.ts")
        self.assertEqual(validate_path("画布/蓝色.ts"),"画布/蓝色.ts")

    def test_path_semantics_and_repeated_detection(self):
        for path in ("x.java", "simple", ".py", ".hidden.ts", "a.cpp/.", "a/x.", "a.b/x",
                     "名字.ets", "p.h", "h.C", "p.d.ts", r"C:\A\v.c", "t/a.c/",
                     "..py", "...ts", "abc..js", "d/..py", "//server/share.foo"):
            self.assertEqual(_suffix(path),PurePath(path).suffix,path)
        src = {"title.h":b"int title;", "ui.C":b'#include "title.h"\n'}
        old = Evaluator(src)
        self.assertEqual(old.language_of("title.h"),"cpp")
        self.assertEqual(old.updated({"title.h":src["title.h"],"ui.c":src["ui.C"]}).language_of("title.h"),"c")
        self.assertEqual(old.updated({"title.h":src["title.h"]}).source_error("title.h"),
                         "ambiguous .h file: specify c or cpp")
