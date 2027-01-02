"""Whole-clause type resolution and ordered exception set subtraction."""
from copy import deepcopy
from unittest import TestCase

from jstring import Inspector, Request
from jstring.review import review
from jstring.review_context import context_json
from jstring.review_queue import select
from jstring.shape_schema import digest
from tests.test_review_contract import record

FACT = "exception_declaration"
QUEUE = "exception-declaration"
PY = "def paint():\n    try:\n        draw()\n    "
JAVA = "class Board { static void draw() %s { } }"


def ask(src, term, prop="general-catch", path="page.py", extra=None):
    pos = src.encode().index(term.encode())
    req = Request(path, pos, pos+len(term.encode()), FACT, dict(property=prop))
    return Inspector({path:src, **(extra or {})}).decide(req).to_dict()


def java_types(decl, extra=None):
    return ask(JAVA % decl, decl, "general-throws", "Board.java", extra)


def py_clause(past, clause, prop):
    return ask(PY + past + clause + "\n", clause, prop)["answer"]["facts"][FACT]


class ExceptionDeclaration(TestCase):
    def test_throws_and_java_shadowing(self):
        f = java_types("throws java.lang.Exception, Error")["answer"]["facts"][FACT]
        self.assertTrue(f["general"])
        self.assertIn("NumberFormatException", f["declared"])
        self.assertNotIn("Throwable", f["declared"])
        self.assertEqual(java_types("throws IllegalArgumentException")["answer"]["facts"][FACT]["comparison"],
                         "absent")
        other = {"Exception.java":"class Exception extends java.lang.Exception {}"}
        self.assertEqual(java_types("throws Exception", other)["reason"], "unsupported")
        self.assertTrue(java_types("throws java.lang.Exception",other)["answer"]["facts"][FACT]["general"])

    def test_java_union_and_partial_overlap(self):
        clause = "catch (RuntimeException e) { }"
        source = ("class Page { static void paint() { try { draw(); } "
                  "catch (NumberFormatException | ArithmeticException e) { } " + clause + " } }")
        f = ask(source, clause, "overlapping-catch", "Page.java")["answer"]["facts"][FACT]
        self.assertEqual(f["coveredEarlier"], ["ArithmeticException","NumberFormatException"])
        self.assertIn("IllegalArgumentException", f["remaining"])
        self.assertFalse(f["fullyCovered"])
        self.assertFalse(f["general"])

    def test_earlier_python_handler_consumes_a_whole_family(self):
        f = py_clause("except LookupError: pass\n    ", "except (KeyError, IndexError) as err: pass",
                      "shadowed-catch")
        self.assertTrue(f["fullyCovered"])
        self.assertEqual(f["remaining"], [])
        self.assertEqual(f["comparison"], "present")
        f = py_clause("except Exception: pass\n    ", "except: pass", "shadowed-catch")
        self.assertTrue(f["general"])
        self.assertIn("KeyboardInterrupt", f["remaining"])
        self.assertNotIn("ValueError", f["remaining"])

    def test_ambiguous_names_groups_and_wrong_node(self):
        for clause in ("except* ValueError: pass", "except (Exception, Missing): pass"):
            self.assertEqual(ask(PY+clause,clause)["reason"], "unsupported")
        clause = "except Exception: pass"
        self.assertEqual(ask(PY.replace("paint()", "paint(Exception)")+clause, clause)["reason"], "unsupported")
        self.assertEqual(ask(PY+clause, "Exception")["reason"], "unsupported")
        self.assertEqual(ask(PY+clause,clause,"unknown")["reason"], "invalid_input")

    def test_review_replays_prior_coverage(self):
        clause = "except LookupError: pass"
        old = PY + "except ArithmeticError: pass\n    " + clause
        new = old.replace("ArithmeticError", "Exception")

        def paired(b):
            return review({"page.py":old.encode()}, {"page.py":b.encode()}, [record("page.py",b,clause)],
                          before_records=[record("page.py",old,clause)], facts=FACT,
                          contract={"property":"shadowed-catch"}, whole_match=True)

        base = paired(old)
        self.assertFalse(select(base,QUEUE)[0])
        changed = paired(new)
        self.assertTrue(select(changed,QUEUE)[0])
        self.assertIn(b'"fullyCovered":true',context_json(changed,queue=QUEUE))
        for edit in (lambda f:f.update(remaining=[]), lambda f:f.update(general=True),
                     lambda f:f["prior"].clear(),
                     lambda f:f["prior"][0]["types"][0].update(name="Exception"),
                     lambda f:f["selected"]["types"][0].update(site=f["site"])):
            report = deepcopy(base)
            f = report["items"][0]["after"]["facts"][FACT]
            edit(f)
            f["evidenceTag"] = digest({k:v for k,v in f.items() if k!="evidenceTag"})
            self.assertTrue(select(report,QUEUE)[0])
