"""Unit controls for the component role replay and its hand-marked witnesses."""
from collections import Counter
from copy import deepcopy
import unittest

from evaluation.quality import component_roles as roles


def _sample(name, step):
    return next(r for r in roles.inventory()["rows"] if r["stream"] == name and r["step"] == step)


def _mock(row):
    """Construct a simulated response solely from manually annotated roles."""
    sources, contract = row["sources"], row["contract"]

    def at(ref):
        return roles._position(sources, ref)

    result = dict(kind="architecture", check=row["group"], complete=row["complete"],
                  status=row["status"], observed=row["observed"], reasons=[] if row["complete"] else ["open"],
                  modules=[], definitions=[], sites=[])
    if row["status"] == "unknown" and not row["sites"]:
        result["check"] = None
        return result
    result["modules"] = [at((k, 0, len(v.encode()))) for k, v in sources.items()]
    if row["group"] == "manager":
        result["definitions"] = [dict(at(ref), role="operation") for ref in contract["operations"]]
        result["sites"] = [dict(at(site), caller=at(caller), target=at(target), role=role)
                           for site, caller, target, role in row["sites"]]
    else:
        for field, role in (("adapters", "adapter"), ("ordinary", "ordinary")):
            for ref in contract[field]:
                result["definitions"].append(dict(at(ref), role=role, outside=ref in row["misplaced"]))
    return result


class ComponentRoleControls(unittest.TestCase):
    def test_inventory_and_manually_assigned_roles(self):
        rows = roles.inventory()["rows"]
        self.assertEqual(Counter(r["stream"] for r in rows),
                         {"java-manager": 9, "python-manager": 9, "java-adapter": 8, "python-adapter": 8})
        self.assertEqual(Counter(r["status"] for r in rows), {"deviation": 15, "conforms": 12, "unknown": 7})
        for row in rows:
            with self.subTest(name=row["stream"], step=row["step"]):
                response = _mock(row)
                self.assertIsNone(roles._grade(row, response, deepcopy(response)))
                self.assertNotIn("expected", row["contract"])
                self.assertNotIn("misplaced", row["contract"])

    def test_same_length_edit_different_binding(self):
        for lang in ("python", "java"):
            before, after = [_sample(lang + "-manager", i) for i in (1, 2)]
            self.assertNotEqual(before["contract"]["snapshot"], after["contract"]["snapshot"])
            self.assertEqual(before["contract"]["operations"], after["contract"]["operations"])
            a, b = before["sources"], after["sources"]
            self.assertEqual({k: len(v.encode()) for k, v in a.items()}, {k: len(v.encode()) for k, v in b.items()})
            self.assertEqual([before["status"], after["status"]], ["conforms", "deviation"])
            answer = _mock(after)
            answer["sites"][-1]["target"]["byteOffset"]["start"] += 1
            self.assertEqual(roles._grade(after, answer, answer), "sites")

    def test_partial_witness_keeps_unresolved_site(self):
        for name, step in (("python-manager", 3), ("java-manager", 5)):
            row = _sample(name, step)
            response = _mock(row)
            self.assertEqual(response["observed"], 1)
            self.assertIs(response["complete"], False)
            self.assertEqual(Counter(s["role"] for s in response["sites"]),
                             {"allowed": 1, "outside": 1, "unresolved": 1})
            self.assertEqual(roles._grade(row, response, dict(response, complete=True)), "unstable")
            response["sites"].pop()
            self.assertEqual(roles._grade(row, response, response), "sites")

    def test_bad_placement_cannot_pass_by_count_or_filename(self):
        for stream in ("python-adapter", "java-adapter"):
            row = _sample(stream, 3)
            mocked = _mock(row)
            self.assertEqual(mocked["observed"], 2)
            for d in mocked["definitions"]:
                d["outside"] = not d["outside"]
            self.assertEqual(roles._grade(row, mocked, mocked), "definitions")
            altered = dict(row, misplaced=[])
            actual = _mock(row)
            self.assertEqual(roles._grade(altered, actual, actual), "misplaced")

    def test_invalid_document_must_clear_evidence(self):
        row = _sample("python-adapter", 5)
        response = _mock(row)
        self.assertTrue(roles._rejected(response))
        response["definitions"] = [dict(role="adapter")]
        self.assertFalse(roles._rejected(response))
        self.assertEqual(roles._grade(row, response, response), "unexpected-evidence")

    def test_public_placement_update_and_old_scope(self):
        first, second = [_sample("python-adapter", i) for i in (1, 2)]
        state, initial, _ = roles._probe(first, None)
        self.assertEqual(initial["issues"], [])
        _, changed, _ = roles._probe(second, state)
        self.assertEqual(changed["issues"], [])
        self.assertEqual(changed["answer"]["observed"], 1)
        self.assertEqual(changed["updated"], changed["answer"])
        self.assertTrue(roles._rejected(changed["stale"]))
        self.assertTrue(roles._rejected(changed["future"]))

    def test_public_manager_evidence_is_detached(self):
        row = _sample("python-manager", 6)
        state, answer, _ = roles._probe(row, None)
        self.assertEqual(answer["issues"], [])
        answer["answer"]["sites"].clear()
        _, scope, contract, previous = state
        self.assertEqual(scope.describe(contract), previous)
        self.assertEqual(previous["sites"][0]["role"], "allowed")


if __name__ == "__main__":
    unittest.main()
