"""An optional local cache must be removable and safe to ignore on failure."""
import json
import subprocess
import sys
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from jstring.review import review
from jstring.review_cache import _FILE, _LIMIT


BASE = {"private_layout.py": b"def privateWidth(privateSize): return privateSize + 8675309\n"
                             b"def privateHeight(): return 7\n"}
HEAD = {"private_layout.py": BASE["private_layout.py"].replace(b"7\n", b"91\n")}


class ReviewCacheTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.cache = Path(folder.name) / "cache"
        self.path = self.cache / _FILE

    def run_review(self, before=BASE, after=HEAD, facts="parameters", **options):
        stats = {}
        result = review(before, after, facts=facts, cache_dir=self.cache, stats=stats, **options)
        self.assertEqual(result, review(before, after, facts=facts, **options))
        return stats

    def test_opt_in_warm_hits_and_default_output(self):
        with patch("jstring.review_cache.ReviewCache", side_effect=AssertionError("unexpected cache")):
            review(BASE, HEAD, facts="parameters")
        self.assertFalse(self.cache.exists())
        for facts in ("parameters", "aliases", "interproc", "ir,reaching,dominance", None):
            with self.subTest(facts=facts):
                cold = self.run_review(facts=facts)
                self.assertEqual((cold["cacheHits"], cold["cacheMisses"], cold["cacheWrites"]), (0, 3, 4))
                warm = self.run_review(facts=facts)
                self.assertEqual((warm["cacheHits"], warm["cacheMisses"], warm["cacheWrites"]), (3, 0, 0))
                self.assertEqual((warm["beforeEvaluated"], warm["afterEvaluated"], warm["reused"]), (0, 0, 1))
                data = self.path.read_bytes()
                self.assertLessEqual(len(data), _LIMIT)
                for secret in (b"8675309", b"privateSize", b"privateWidth", b"private_layout", b"return "):
                    self.assertNotIn(secret, data)

    def test_second_process_reads_without_evaluating_the_sources(self):
        self.run_review()
        program = """
import json
from pathlib import Path
import sys
from jstring.review import review
from tests.test_review_cache import BASE, HEAD
stats = {}
review(BASE, HEAD, facts='parameters', stats=stats, cache_dir=Path(sys.argv[1]))
print(json.dumps(stats))
"""
        result = subprocess.run([sys.executable, "-B", "-c", program, str(self.cache)],
                                cwd=Path(__file__).resolve().parents[1], text=True,
                                capture_output=True, check=True, timeout=15)
        self.assertEqual(json.loads(result.stdout)["cacheHits"], 3)

    def test_option_schema_and_parser_version_isolation(self):
        self.run_review()
        self.assertEqual(self.run_review(include_values=True)["cacheHits"], 0)
        self.assertEqual(self.run_review(include_values=False)["cacheHits"], 0)
        self.assertEqual(self.run_review(max_records=99)["cacheHits"], 0)
        self.run_review()
        with patch("jstring.review_cache._version", return_value="new-version"):
            self.assertEqual(self.run_review()["cacheHits"], 0)
        self.run_review()
        with patch("jstring.review_cache.__version__", "new-release"):
            self.assertEqual(self.run_review()["cacheHits"], 0)
        self.run_review()
        with patch("jstring.review_cache._SCHEMA", 999):
            self.assertEqual(self.run_review()["cacheHits"], 0)

    def test_invalidate_for_edited_removed_and_unavailable_sources(self):
        self.run_review()
        for changed in ({"ui.py": BASE["private_layout.py"]}, {**HEAD, "extra.py": b"def gap(): return 7"},
                        {"private_layout.py": b"def gap(: return 7"}):
            with self.subTest(changed=changed):
                stats = self.run_review(None, changed)
                self.assertEqual(stats["cacheHits"], 0)
                self.assertGreater(stats["afterEvaluated"], 0)

    def test_does_not_store_raw_values_or_field_keys(self):
        files = {"panel.py": b'def paint(box):\n    box["internalPanelMetric"] = 8675309\n    return box\n'}
        self.assertEqual(self.run_review(None, files, "aliases")["cacheWrites"], 1)
        original = self.path.read_bytes()
        for token in (b"internalPanelMetric", b"8675309", b"box", b"paint"):
            self.assertNotIn(token, original)
        self.assertEqual(self.run_review(None, files, "value", include_values=True)["cacheWrites"], 0)
        self.assertEqual(original, self.path.read_bytes())

    def test_damage_or_storage_errors_fall_back_to_fresh_analysis(self):
        self.run_review()
        envelope = json.loads(self.path.read_bytes())
        bad = json.dumps({**envelope, "checksum": "invalid"}).encode()
        for data in (b"{", b"not a cache", bad, b"x" * (_LIMIT + 1)):
            self.path.write_bytes(data)
            self.assertEqual(self.run_review()["cacheHits"], 0)
            self.assertEqual(self.run_review()["cacheHits"], 3)
        self.path.write_bytes(b"{")
        with patch("jstring.review_cache.os.replace", side_effect=OSError("read-only cache")):
            self.assertEqual(self.run_review()["cacheWrites"], 0)
        self.assertEqual(list(self.cache.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), b"{")

    def test_malformed_but_valid_json_and_old_schema_are_misses(self):
        self.run_review()
        valid = json.loads(self.path.read_bytes())
        for bad in ([], {"entries": None}, {**valid, "schema": 0}):
            self.path.write_text(json.dumps(bad))
            self.assertEqual(self.run_review()["cacheHits"], 0)
        for bad in (None, [], {"complete": True, "reasons": []},
                    {"complete": True, "reasons": [], "calls": [], "valueParameters": [99],
                     "unusedParameters": [], "conditionParameters": [], "parameterCount": 1}):
            # Check row validation independently of the envelope checksum.
            rows = {key: {"parameters": bad} for key in valid["entries"]}
            encoded = json.dumps(rows, separators=(",", ":")).encode()
            self.path.write_text(json.dumps(dict(valid, entries=rows, checksum=sha256(encoded).hexdigest())))
            self.assertEqual(self.run_review()["cacheHits"], 0)
            self.assertEqual(self.run_review()["cacheHits"], 3)

    def test_skip_symlink_targets(self):
        self.cache.mkdir()
        other = self.cache.parent / "outside"
        other.write_bytes(b"leave intact")
        try:
            self.path.symlink_to(other)
        except OSError:
            self.skipTest("symlinks unavailable")
        self.assertEqual(self.run_review()["cacheWrites"], 0)
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(other.read_bytes(), b"leave intact")
