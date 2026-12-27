"""A reused syntax tree must behave exactly like a cold source snapshot."""
import gc
import unittest
import weakref
from unittest.mock import Mock, patch

from tree_sitter import Parser

from jstring import Evaluator
from jstring.languages import grammar


class IncrementalTests(unittest.TestCase):
    def test_parse_only_changed_bytes_and_refresh_imported_value(self):
        files = {"panel.py": "from labels import TITLE\ncaption(TITLE)",
                 "labels.py": 'TITLE = "首页"', "other.py": b'NAME = "news"'}
        original = Evaluator(files, explain=True)
        before = original.at_position("panel.py", 2, 10).to_dict()
        self.assertEqual(before["values"], ["首页"])
        files["panel.py"] = files["panel.py"].encode()
        files["other.py"] = files["other.py"].decode()
        files["labels.py"] = '\n\nTITLE = "目录"'
        parser = Mock(wraps=Parser(grammar("python")))
        with patch("jstring.engine.Parser", return_value=parser):
            current = original.updated(files)
            parser.parse.assert_called_once_with(files["labels.py"].encode())
            current = current.updated(dict(reversed(files.items())))
            self.assertEqual(parser.parse.call_count, 1)
        after = current.at_position("panel.py", 2, 10).to_dict()
        self.assertEqual(after, Evaluator(files, explain=True).at_position("panel.py", 2, 10).to_dict())
        self.assertEqual(after["values"], ["目录"])
        self.assertEqual(after["explanation"]["steps"][0]["line"], 3)
        self.assertEqual(original.at_position("panel.py", 2, 10).to_dict(), before)

    def test_java_changed_removed_renamed_and_readded_declarations(self):
        source = "class Panel { String title(){return Labels.TITLE;} }"
        files = {"Panel.java": source, "Labels.java": 'class Labels { static final String TITLE="A"; }'}
        start = source.index("Labels.TITLE")
        end = start + len("Labels.TITLE")
        snapshot = Evaluator(files)
        for expected, dependency in [
            ("A", files["Labels.java"]),
            ("B", 'class Labels { static final String TITLE="B"; }'),
            (None, None),
            ("A", files["Labels.java"]),
        ]:
            updated = {"NewPanel.java": source}
            if dependency is not None:
                updated["Labels.java"] = dependency
            snapshot = snapshot.updated(updated)
            self.assertEqual(snapshot.source_error("Panel.java"), "source not provided")
            result = snapshot.at("NewPanel.java", start, end)
            self.assertEqual(result.to_dict(), Evaluator(updated).at("NewPanel.java", start, end).to_dict())
            self.assertEqual(result.values, (expected,) if expected else ())
            self.assertNotIn("explanation", result.to_dict())

    def test_header_language_recomputed_for_identical_content(self):
        headers = {"labels.h": '#include "base.h"\n', "base.h": 'static const char TITLE[] = "Menu";'}
        use = '#include "labels.h"\nvoid show(void){caption(TITLE);}'
        current = Evaluator({**headers, "ui.c": use})
        self.assertEqual(current.language_of("base.h"), "c")
        for callers, lang in [({"ui.cpp": use}, "cpp"), ({"ui.cpp": use, "ui.c": use}, None),
                              ({"ui.c": use}, "c"), ({}, None)]:
            files = {**headers, **callers}
            current = current.updated(files)
            fresh = Evaluator(files)
            for header in headers:
                self.assertEqual(current.language_of(header), lang)
                self.assertEqual(current.source_error(header), fresh.source_error(header))
            for file in callers:
                pos = use.index("TITLE")
                value = current.at(file, pos, pos + 5)
                self.assertEqual(value, fresh.at(file, pos, pos + 5))
                self.assertEqual(value.values, ("Menu",) if lang else ())

    def test_language_overrides_are_per_snapshot(self):
        files = {"title.txt": 'caption("Menu")'}
        snapshot = Evaluator(files, languages={"title.txt": "py"})
        with patch("jstring.engine.Parser", side_effect=AssertionError("unexpected parse")):
            same = snapshot.updated(files, languages={"title.txt": "python"})
        self.assertEqual(same.at("title.txt", 8, 14).values, ("Menu",))
        parser = Mock(wraps=Parser(grammar("javascript")))
        with patch("jstring.engine.Parser", return_value=parser):
            changed = same.updated(files, languages={"title.txt": "js"})
            parser.parse.assert_called_once()
        self.assertEqual(changed.language_of("title.txt"), "javascript")
        self.assertEqual(changed.updated(files).source_error("title.txt"),
                         Evaluator(files).source_error("title.txt"))

    def test_failure_and_recovery_do_not_keep_old_positions(self):
        file = "panel.py"
        good = {file: 'caption("Hi")'}
        snapshot = Evaluator(good, explain=True)
        for data in [b'caption("\xff")', 'caption("Hi"', '\ncaption("Hi")']:
            files = {file: data}
            snapshot = snapshot.updated(files)
            fresh = Evaluator(files, explain=True)
            self.assertEqual(snapshot.source_error(file), fresh.source_error(file))
            self.assertEqual(snapshot.at(file, 8, 12).kind, "unknown")
            self.assertEqual(snapshot.at_position(file, 2, 10).to_dict(),
                             fresh.at_position(file, 2, 10).to_dict())
        self.assertEqual(snapshot.at_position(file, 2, 10).values, ("Hi",))

    def test_no_reference_to_older_snapshots(self):
        sources = {"title.py": 'caption("Hello")'}
        ev = Evaluator(sources, explain=True)
        previous = weakref.ref(ev)
        ev = ev.updated(sources)
        gc.collect()
        self.assertIsNone(previous())
        self.assertEqual(ev.at("title.py", 8, 15).values, ("Hello",))
