import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import call, patch

from jstring.cli import main
from jstring.engine import Evaluator


SCREEN = "src/Screen.java"
PANEL = "src/Panel.java"
SOURCE = (
    'class Screen {\r\n'
    '  void show() { /* 🌟 标题 */ setTitle("主页"); setTitle("详情"); }\r\n'
    '}\r\n'
)
FILES = {
    Path(SCREEN): SOURCE.encode(),
    Path(PANEL): SOURCE.replace("Screen", "Panel").replace("主页", "设置").encode(),
}


def span(text, file=SCREEN):
    start = FILES[Path(file)].index(text.encode())
    end = start + len(text.encode())
    return {"text": text, "range": {"byteOffset": {"start": start, "end": end}}}


def hit(title="主页", file=SCREEN):
    caption = span(f'"{title}"', file)
    return {
        "file": file,
        **span(f'setTitle("{title}")', file),
        "metaVariables": {"single": {"TITLE": caption}},
        "message": "界面标题",
    }


class CliTests(unittest.TestCase):
    def setUp(self):
        # A path not explicitly provided by a test must never be opened.
        reader = patch.object(Path, "read_bytes", autospec=True, side_effect=FILES.__getitem__)
        self.read = self.enterContext(reader)

    def invoke(self, *args, stdin=""):
        stdout = io.StringIO()
        with patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(stdout):
            self.assertEqual(main(args), 0)
        return [json.loads(line) for line in stdout.getvalue().splitlines()]

    def test_at_byte_range_and_character_position(self):
        offsets = span('"主页"')["range"]["byteOffset"]
        expected = [{"kind": "constant", "values": ["主页"], "reason": None}]
        result = self.invoke(
            "at", SCREEN, "--start", str(offsets["start"]), "--end", str(offsets["end"]),
            "--with-source", PANEL,
        )
        self.assertEqual(result, expected)
        self.assertEqual(self.read.call_args_list, [call(Path(SCREEN)), call(Path(PANEL))])
        column = SOURCE.splitlines()[1].index("主") + 1
        self.assertEqual(self.invoke("at", SCREEN, "--line", "2", "--column", str(column)), expected)

    def test_array_groups_files_without_reordering_or_losing_fields(self):
        rows = [hit(), hit("设置", PANEL), hit("详情"), hit()]
        rows[0]["file"] = os.path.abspath(SCREEN)
        rows[2]["file"] = "./" + SCREEN
        with patch.object(Evaluator, "at_many", autospec=True, side_effect=Evaluator.at_many) as calls:
            result = self.invoke(
                "annotate", SCREEN, PANEL, "--capture", "TITLE", stdin="\n" + json.dumps(rows, indent=2)
            )
        self.assertEqual(calls.call_count, 2)
        values = [row.pop("stringValue")["values"] for row in result]
        self.assertEqual(values, [["主页"], ["设置"], ["详情"], ["主页"]])
        self.assertEqual(result, rows)

    def test_dollar_prefix_falls_back_only_when_exact_key_absent(self):
        exact = hit()
        single = exact["metaVariables"]["single"]
        single["$TITLE"] = single["TITLE"]
        single["TITLE"] = None
        data = json.dumps([exact, hit("详情")])
        result = self.invoke("annotate", SCREEN, "--capture", "$TITLE", stdin=data)
        self.assertEqual([row["stringValue"]["values"] for row in result], [["主页"], ["详情"]])

    def test_bindings_select_one_capture_per_rule_and_preserve_unmapped_rows(self):
        caption = dict(hit(), ruleId="ui-caption")
        tab = dict(hit("详情"), ruleId="ui-tab")
        single = tab["metaVariables"]["single"]
        single["TEXT"] = single.pop("TITLE")
        rows = [caption, hit(), tab, dict(hit(), ruleId="ui-other"), dict(hit(), ruleId=[])]
        mapping = b'{"ui-caption":"TITLE","ui-tab":"TEXT"}'
        with patch.dict(FILES, {Path("ui.json"): mapping}):
            result = self.invoke("annotate", SCREEN, "--bindings", "ui.json", stdin=json.dumps(rows))
        values = [row.pop("stringValue") for row in result]
        self.assertEqual(result, rows)
        self.assertEqual([value["values"] for value in values], [["主页"], [], ["详情"], [], []])
        for i in (1, 3, 4):
            self.assertEqual(values[i]["kind"], "unknown")
            self.assertIn("ruleId", values[i]["reason"])

    def test_invalid_bindings_are_rejected(self):
        for data, reason in [
            (b"[]", "JSON object"),
            (b'{" ":"TITLE"}', "ruleId"),
            (b'{"ui-caption":""}', "nonempty string"),
            (b'{"ui-caption":["TITLE"]}', "nonempty string"),
            (b'{"ui-tab":"TITLE","ui-tab":"TEXT"}', "duplicate key"),
            (b'\xff', "utf-8"),
        ]:
            with self.subTest(data=data), patch.dict(FILES, {Path("ui.json"): data}):
                with redirect_stderr(io.StringIO()) as errors, self.assertRaises(SystemExit) as exc:
                    self.invoke("annotate", SCREEN, "--bindings", "ui.json")
                self.assertEqual(exc.exception.code, 2)
                self.assertIn("--bindings ui.json", errors.getvalue())
                self.assertIn(reason, errors.getvalue())

    def test_annotate_requires_exactly_one_capture_option(self):
        for args in [(), ("--bindings", "ui.json", "--capture", "TITLE")]:
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.invoke("annotate", SCREEN, *args)
        self.read.assert_not_called()

    def test_ndjson_batch_boundary(self):
        row = hit()
        data = "\n".join(json.dumps(dict(row, index=i)) for i in range(1025))
        result = self.invoke("annotate", SCREEN, "--capture", "TITLE", stdin=data)
        self.assertEqual([record["index"] for record in result], list(range(1025)))
        self.assertTrue(all(record["stringValue"]["values"] == ["主页"] for record in result))

    def test_ndjson_mismatches_keep_records_and_never_open_input_paths(self):
        rows = [hit() for _ in range(11)]
        rows[0]["file"] = "other/Screen.java"
        del rows[1]["metaVariables"]
        rows[2]["text"] = 'setTitle("别名")'
        rows[3]["metaVariables"]["single"]["TITLE"]["text"] = '"别名"'
        rows[4]["metaVariables"]["single"]["TITLE"]["range"]["byteOffset"]["start"] += 1
        rows[5]["metaVariables"]["single"]["TITLE"] = span('"详情"')
        rows[6]["range"]["byteOffset"]["end"] = -1
        rows[7]["metaVariables"]["single"] = None
        rows[8]["file"] = "\ud800"
        rows[9]["file"] = [SCREEN]
        result = self.invoke(
            "annotate", SCREEN, "--capture", "TITLE", stdin="\n\n".join(json.dumps(row) for row in rows)
        )
        self.read.assert_called_once_with(Path(SCREEN))
        values = [row.pop("stringValue") for row in result]
        self.assertEqual(result, rows)
        for value in values[:-1]:
            self.assertEqual(value["kind"], "unknown")
            self.assertEqual(value["values"], [])
            self.assertTrue(value["reason"])
        self.assertEqual(values[-1]["values"], ["主页"])

    def test_invalid_input_is_reported(self):
        for data, message in [
            ('{"stringValue":42}', "already has a stringValue"),
            ('{"text":null,"text":"title"}', "duplicate key"),
            ("{}\n{", "line 2"),
            ("[null]", "record 1"),
        ]:
            with self.subTest(data=data), redirect_stderr(io.StringIO()) as errors:
                with self.assertRaises(SystemExit) as exc:
                    self.invoke("annotate", SCREEN, "--capture", "TITLE", stdin=data)
                self.assertEqual(exc.exception.code, 2)
                self.assertIn(message, errors.getvalue())

    def test_at_requires_paired_coordinates(self):
        for args in [("--start", "1"), ("--line", "2", "--end", "3"), ("--line", "0", "--column", "1")]:
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.invoke("at", SCREEN, *args)
        self.read.assert_not_called()
