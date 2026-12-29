"""Compare full experimental decisions, independently of the package release tag."""
import json
from pathlib import Path

from jstring import __version__


def assert_report(test, actual, filename):
    folder = Path(__file__).resolve().parents[1] / "evaluation" / "cwe" / "results" / "catalog"
    expected = json.loads((folder / filename).read_bytes())
    expected["engine"]["sourceFlow"] = __version__
    test.assertEqual(actual, expected, filename)
