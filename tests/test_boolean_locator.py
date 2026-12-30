import hashlib
import json
import os
import unittest

from evaluation.quality import boolean_locator as locator


class Locator(unittest.TestCase):
    def test_lock(self):
        root = locator.RULES.parent
        lock = json.loads((root / "boolean_locator_lock.json").read_text(encoding="utf8"))
        files = [locator.RULES.with_suffix(".py"), *locator.RULES.glob("*.yml")]
        self.assertEqual(lock["sha256"], {
            path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in files
        })

    def test_no_anchor(self):
        root = locator._parser("python").parse(b"def paint(): return ink and paper").root_node
        self.assertEqual(list(locator._review("python", root, {})), [])

    def test_unselectable(self):
        files = {"empty.py": "def paint(:", "drawing.txt": "red or blue"}
        self.assertEqual(locator.scan(files, "unused"), dict.fromkeys(files, []))

    @unittest.skipUnless(os.getenv("BOOLEAN_LOCATOR_LIVE"), "optional ast-grep integration")
    def test_drawings(self):
        sources = {
            "py": "# 画\r\ndef ink():\r\n if red and blue: return True\r\n if dark: return False\r\n",
            "java": "class Ink {boolean paint(){return red && blue;}}",
            "ets": "function paint(): boolean {return red && blue;}",
            "c": "int paint(){return red && blue;}",
            "cpp": "bool paint(){return red && blue;}",
            "go": "package ink\nfunc paint() bool {return red && blue}\n",
            "rs": "fn paint()->bool {if dark {return true;} red && blue}",
            "sql": "SELECT red AND blue AS ink FROM palette WHERE dark OR light;",
        }
        for ext in ("js", "ts", "tsx"):
            sources[ext] = "/* 绘画 */ function paint(){return red && blue;}"
        files = {"色/ink." + ext: text for ext, text in sources.items()}
        files.update({"join.sql": "SELECT * FROM paints JOIN colors ON paints.id = colors.id;",
                      "more.py": "def ink(): return (light or dark)",
                      "blank.js": "function ink(){return;}"})
        results = locator.scan(files, os.environ["AST_GREP"])
        self.assertEqual(files.keys(), results.keys())
        expected = {
            "py": [("if", "red and blue"), ("return", "True"), ("return", "False")],
            "rs": [("if", "dark"), ("return", "true"), ("tail", "red && blue")],
            "sql": [("projection", "red AND blue"), ("where", "dark OR light")],
            "more.py": [("return", "(light or dark)")], "join.sql": [], "blank.js": [],
        }
        for name, rows in results.items():
            raw = files[name].encode()
            for row in rows:
                self.assertLessEqual(row["anchor_start"], row["start"])
                self.assertLessEqual(row["end"], row["anchor_end"])
                self.assertLessEqual(row["anchor_end"], len(raw))
            key = name.split(".")[-1] if "/" in name else name
            self.assertEqual([(r["role"], raw[r["start"]:r["end"]].decode()) for r in rows],
                             expected.get(key, [("return", "red && blue")]), name)
