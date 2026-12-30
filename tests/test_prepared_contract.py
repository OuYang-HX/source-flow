"""Compare a sequence of painting lessons with independent cold calls."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from jstring.review import review, PreparedBase
from jstring.structure import units


def lesson(tone="rose"):
    return {
        "Palette.java": b"// paint a flower\r\n" * 60 +
            ('class Palette { static String tone() { return "' + tone + '"; } }').encode(),
        "Brush.java": b"class Brush { String stroke() { return Palette.tone(); } }",
        "brush.py": b'def stroke(): return "rose"\n',
    }


def observe(before, after, **kwargs):
    stats = {"caller": 42}
    try:
        report = review(before, after, stats=stats, **kwargs)
    except (ValueError, TypeError) as exc:
        return type(exc), exc.args, stats
    return None, report, stats


class PaintingContract(TestCase):
    def test_mixed_lessons(self):
        base = lesson()
        blue = lesson("sky blue")
        other = {"brush.js": b'function stroke() { return "gold"; }'}
        requests = [
            (base, blue, {"facts": "syntax"}),
            (base, blue, {"java_index": "syntax", "incremental_syntax": False}),
            (base, blue, {"max_records": 5}),
            (other, {"stroke.py": base["brush.py"]}, {}),
            (base, base | {"Palette.java": b"class Palette {"}, {}),
            (base, blue, {"java_index": "invalid"}),
            (base, blue, {"captures": "SHADE"}),
            (base, blue, {"incremental_syntax": 0}),
            (base, {}, {}),
            (base, lesson("lavender"), {}),
            (dict(reversed(list(base.items()))), lesson("sky blue"), {"facts": "syntax"}),
        ]
        for policy in ("syntax", "declarations"):
            options = dict(facts="value", incremental_syntax=True, java_index=policy)
            with TemporaryDirectory(dir=Path(__file__).parent) as tmp:
                def series(folder, **extra):
                    return [observe(a, b, cache_dir=Path(tmp) / folder,
                                    **(options | overrides | extra))
                            for a, b, overrides in requests]

                expected = series("cold")
                self.assertEqual([i for i, row in enumerate(expected) if row[0]],
                                 [2, 5, 6, 7])
                self.assertEqual(expected[0][2]["incrementalFiles"], 1)
                self.assertGreater(expected[-1][2]["cacheHits"], 0)
                prepared = PreparedBase(base, java_index=policy, incremental_syntax=True)
                self.assertEqual(expected, series("warm", prepared_base=prepared))

    def test_root_lifetime(self):
        base = lesson()
        heads = [lesson("gold"), lesson("violet"), lesson()]
        options = dict(incremental_syntax=True, facts="control")
        expected = [observe(base, head, **options) for head in heads]
        prepared = PreparedBase(base, incremental_syntax=True)
        roots = [prepared._template.root_of(path) for path in base]
        saved = prepared._inventory.copy()
        self.assertEqual(set(saved), {id(root) for root in roots})
        with patch("jstring.review.units", wraps=units) as walk:
            for head, result in zip(heads, expected):
                self.assertEqual(observe(base, head, prepared_base=prepared, **options), result)
                self.assertEqual(saved, prepared._inventory)
                for path, root in zip(base, roots):
                    self.assertIs(root, prepared._template.root_of(path))
                    self.assertEqual(root.text, base[path])
            self.assertEqual(walk.call_count, 2)
            first, second = [call.args[0] for call in walk.call_args_list]
            self.assertIsNot(first, second)
            self.assertEqual([first.text, second.text], [h["Palette.java"] for h in heads[:2]])
