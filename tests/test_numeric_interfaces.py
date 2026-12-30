"""Closed external inputs, ordinary independent observations and CLI parity."""
from contextlib import redirect_stdout
from importlib.util import find_spec
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from jstring.cli import main
from jstring.inspection import STANDARD
from jstring.review import _Site
from jstring.review_context import _fact_summary
from tests.test_contracts import selected


class NumericInterfaces(unittest.TestCase):
    def inspect(self, source, path, key, contract, hidden):
        view, site = selected(path, source)
        before = view.at(*site, facts=key)
        row = view.assess(*site, fact=key, contract=contract)
        self.assertEqual(before, view.at(*site, facts=key))
        self.assertNotIn(key, STANDARD)
        self.assertTrue(row["facts"][key]["complete"], row)
        f,a,b = site
        record = _Site(f,None,"expr",(a,b),(a,b),facts=row["facts"])
        public = record.render(False)
        for obj in (public,_fact_summary(public)):
            self.assertFalse(set(hidden).intersection(obj["facts"][key]))
        with self.assertRaises(ValueError):
            view.assess(*site,fact=key,contract=dict(contract,spare=True))
        output = io.StringIO()
        args = ["inspect", path, "--start", str(a), "--end", str(b), "--facts", key,
                "--contract", json.dumps(contract)]
        with patch.object(Path,"read_bytes",autospec=True,
                          return_value=source.replace("§","").encode()) as reads, redirect_stdout(output):
            self.assertEqual(main(args), 0)
            reads.assert_called_once_with(Path(path))
        self.assertEqual(json.loads(output.getvalue()), row)
        return row["facts"][key]

    def test_fixed_width_updates_require_parameter_declaration_coordinates(self):
        for ext in ("c","cpp","go"):
            path = "paper."+ext
            source = ("// 宽度\npackage paper\nfunc f(n uint8){ §n++§ }\n" if ext == "go"
                      else "// 宽度\nunsigned char f(unsigned char n){return §n++§;}")
            start = source.encode().index(b"n uint8" if ext=="go" else b"n)")
            arg = dict(start=start,end=start+1,lower="255",upper="255")
            contract = dict(inputs=[arg])
            if ext != "go":
                contract.update(model="i32-l64-ll64")
            fact = "go_updates" if ext=="go" else "native_updates"
            r = self.inspect(source,path,fact,contract,["stored","before","mathematical","storedIntervals"])
            self.assertEqual((r["preservation"],r["stored"]), ("none",dict(lower="0",upper="0")))
            view, site = selected(path,source)
            def ask(inputs):
                return view.assess(*site,fact=fact,contract=dict(contract,inputs=inputs))["facts"][fact]
            for bad in (255, "-0", "00", " 0", "1e2", "０", "3"*21):
                with self.assertRaises(ValueError):
                    ask([dict(arg,lower=bad)])
            for invalid in ([],[arg,arg],[dict(arg,start=site[1],end=site[1]+1)]):
                with self.subTest(lang=ext, args=invalid):
                    if not invalid and ext != "go":
                        # For the native model parameter bounds are optional.
                        self.assertEqual(ask([])["before"], dict(lower="0",upper="255"))
                    else:
                        self.assertFalse(ask(invalid)["complete"])

    def test_numeric_local_result_and_arkts_common_subset(self):
        for ext in ("js","ts","tsx","ets"):
            if ext=="ets" and not find_spec("tree_sitter_arkts"):
                continue
            src = ("function f(): number { return §6 | 1§; }" if ext=="ets" else
                   "function f(){return §4294967296 | 1§;}")
            r = self.inspect(src, "sample."+ext, "number_bits", dict(required="mathematical-integer"),
                             ["value","mathValue","storedValue","operations","domain"])
            self.assertEqual(r["comparison"]["effect"], "preserved" if ext=="ets" else "changed")

    def test_finite_input_influence_never_changes_default_analysis(self):
        code = "class Page { §static int area(int a,int b){return a+b;}§ }"
        r = self.inspect(code, "Page.java", "finite_influence", dict(intervals=[[0,2],[1,4]]),
                         ["inputs","parameters"])
        self.assertEqual(r["status"],"exact")
        self.assertEqual(len(r["parameters"]),2)
