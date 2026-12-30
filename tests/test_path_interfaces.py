"""Opt-in path and declaration facts exposed by an Inspector."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from jstring.cli import main
from jstring.inspection import select_facts
from tests.test_contracts import selected, assess
from tests.test_positional_interfaces import summary, offset, rendered

CASES = {
    "doc_bindings": ("p.java", "class Grid {\n/** @param x */\n§int draw(int x){return x;}§\n}"),
    "projection_names": ("x.sql", "§SELECT§ blue AS a, white AS A FROM palette;"),
    "destructor_dispatch": ("h.cpp", "struct Base { virtual ~Base() = default; }; struct §Leaf§ : Base {};"),
    "serialization_methods": ("c.java", "final class §Key§ implements java.io.Serializable {}"),
    "copy_policy": ("c.cpp", "// 画板\nstruct §Card§ { int *color = nullptr; };"),
    "switch_routes": ("x.java", "class Tile { int part(int n){§switch(n){case 1:n++;default:return n;}§} }"),
    "local_uses": ("file.java", "class Tile { int part(int n){int §card§=2;return card;} }"),
}

_COPY = "copy_policy"
_IMPLICIT = [dict(form="implicit", status="defaulted")]
_BLOCKED = [dict(form="deleted", status="deleted")]


def policy(choices):
    return dict(members=[dict(**offset(CASES[_COPY][1].replace("§",""), "color"),
                              constructor=choices, assignment=choices)])


class PathInterfaces(unittest.TestCase):
    def test_lazy_and_detached(self):
        self.assertEqual(len(select_facts("all")), 16)
        self.assertFalse(set(CASES).intersection(select_facts("all")))
        self.assertLessEqual(set(CASES), set(select_facts("full")))
        checks = dict(doc_bindings=("parameters","checked"), projection_names=("duplicates",1),
                      destructor_dispatch=("levels",2), serialization_methods=("status","default"),
                      copy_policy=("bothCopiesDeleted",False), switch_routes=("transfers",1),
                      local_uses=("firstUses",1))
        for key, example in CASES.items():
            with self.subTest(fact=key):
                v, site = selected(*example)
                first = v.at(*site, facts=key)["facts"][key]
                self.assertEqual(first["complete"], key != _COPY)
                field, value = checks[key]
                self.assertEqual(summary(key,first)[field], value)
                stored = json.dumps(first)
                first["reasons"].append("edited")
                self.assertEqual(json.dumps(v.at(*site, facts=key)["facts"][key]), stored)

    def test_policy_contracts_do_not_leak(self):
        view, site = selected(*CASES[_COPY])
        for options, expected in ((_IMPLICIT,"meets"), (_BLOCKED,"deviates"),
                                  (_IMPLICIT+_BLOCKED,"meets")):
            answer = assess(view,site,_COPY,**policy(options))
            self.assertEqual(answer["verdict"], expected)
            self.assertEqual(summary(_COPY,answer)["checks"], 1)
            self.assertNotIn("color", json.dumps(rendered(_COPY,answer)))
            self.assertTrue(answer["complete"])
            answer["checks"].clear()
            self.assertEqual(len(assess(view,site,_COPY,**policy(options))["checks"]), 1)
            self.assertFalse(view.at(*site,facts=_COPY)["facts"][_COPY]["complete"])

    def test_invalid_policy(self):
        view, site = selected(*CASES[_COPY])
        row = policy(_IMPLICIT)["members"][0]
        for members in (None, [], [row]*33, [dict(row,file="foreign")], [dict(row,start=True)],
                        [dict(row,constructor="deleted")], [dict(row,constructor=[])],
                        [dict(row,assignment=_IMPLICIT*2)], [dict(row,assignment=_BLOCKED*7)],
                        [dict(row,assignment=[dict(form=[],status="deleted")])],
                        [dict(row,assignment=[dict(form="deleted",status="handwritten")])]):
            with self.assertRaises(ValueError):
                assess(view,site,_COPY,members=members)
        for members in ([row,row], [dict(row,end=row["end"]-1)]):
            answer = assess(view,site,_COPY,members=members)
            self.assertEqual(answer["verdict"],"unknown")
            self.assertFalse(answer["complete"])

    def test_cli_policy(self):
        file, text = CASES[_COPY]
        view, (_,start,end) = selected(file,text)
        out = io.StringIO()
        with patch.object(Path,"read_bytes",return_value=text.replace("§","").encode()), redirect_stdout(out):
            main(["inspect",file,"--start",str(start),"--end",str(end),
                  "--facts",_COPY,"--contract",json.dumps(policy(_IMPLICIT))])
        self.assertEqual(json.loads(out.getvalue())["facts"][_COPY]["verdict"],"meets")

    def test_ordinary_fields_are_positions_only(self):
        from tests.test_serialization_methods import _ask

        for head,count in (("int red;",1), ("private volatile int a, b, c;",3),
                           ("static final long serialVersionUID = 11L; transient boolean edge;",2),
                           ("byte tint=3; char s=12; final boolean ready=true; String label=null;",4)):
            for method,outcome in (("void save() throws java.io.IOException {}", "default"),
                                   ("private void readObject(java.io.ObjectInputStream s) {}", "explicit")):
                a = _ask(head+method)
                self.assertEqual(a["status"], outcome)
                self.assertEqual(len(a["ordinaryFields"]),count)
                self.assertTrue(all(set(ref)=={"line","byteOffset"} for ref in a["ordinaryFields"]))
        for bad in ("final int count;", "boolean flag=5;", "byte tint=130;", "int x=1L;",
                    "private int x; long x;", "int serialPersistentFields;", "int x=draw();",
                    "volatile final int score=1;", "float x=true;", "Other key;", "int a[];",
                    "void draw() throws java.lang.String {}", "void draw() throws unknown.Error {}"):
            a = _ask(bad)
            self.assertEqual(a["status"],"unknown",bad)
            self.assertNotIn("ordinaryFields",a)

    def test_arkts_local_comment_form_is_explicit(self):
        key = "doc_bindings"
        for prefix in ("", "export "):
            head = "/** @param shade light */\n" + prefix
            source = head+"§function tint(shade: number): number { return shade; }§"
            v,site = selected("Card.ets",source)
            a = v.at(*site,facts=key)["facts"][key]
            self.assertTrue(a["complete"],a)
            self.assertEqual(a["parameters"]["tags"][0]["index"],0)
            self.assertEqual(a["format"],"jsdoc")

    def test_partial_sql_name_and_doc_shape(self):
        for key,file,source,safe,expected in (
            ("projection_names","a.sql","§SELECT§ *, pin AS n, flag AS n FROM paint;", "duplicates",1),
            ("doc_bindings","Ink.java","class Ink {\n/** @param other size */\n"
             "§int draw(int tall){return tall;}§\n}", "unmatched",1)):
            view,site = selected(file,source)
            report = view.at(*site,facts=key)["facts"][key]
            self.assertEqual(summary(key,report)[safe], expected)
            if key=="projection_names":
                self.assertFalse(report["complete"])
                self.assertEqual(report["status"],"duplicate")
            else:
                self.assertNotIn("other",json.dumps(report))
                self.assertEqual(summary(key,report)["missing"],1)
