"""Exercise path rendering on the immutable two-commit review fixture."""
import json
from unittest import TestCase

from tests import test_review_contract_cli as fixture


class OriginCLI(TestCase):
    setUpClass = classmethod(fixture.ContractCLI.setUpClass.__func__)
    invoke = fixture.ContractCLI.invoke

    def test_position_only_origins(self):
        args = ('{"returns":"parameters"}', "--explain-origins")
        code, out, err = self.invoke(*args)
        self.assertEqual((code,out), (2,b""))
        self.assertIn("--format", err)
        for fmt in ("context", "context-pages"):
            code, out, err = self.invoke(*args,"--format",fmt)
            self.assertEqual(code, 0, err)
            page = json.loads(out)
            self.assertTrue(page["explainOrigins"])
            item, = page["items"]
            for side in ("before","after"):
                traces = item[side]["facts"]["argument_sources"]["originPaths"]
                trace, = traces["paths"]
                roles = [h["role"] for h in trace["hops"]]
                self.assertEqual((roles[0],roles[-1]), ("selected","literal"))
                self.assertIn("formal",roles)
                self.assertIn("argument",roles)
                self.assertNotIn("pick",json.dumps(trace))
