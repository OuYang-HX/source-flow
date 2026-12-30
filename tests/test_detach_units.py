import json
import unittest

from jstring.inspection import _detach_facts


class DetachUnitsTest(unittest.TestCase):
    def test_nested_lists_and_extended_evidence(self):
        shared = []
        point = {"file": "a", "role": "read", "line": 1, "byteOffset": {"end": 3, "start": 1}}
        data = {"flow": {"blocks": [shared, [None, False, 3, "x", shared]],
                         "evidence": [point, dict(point, extra=[shared]),
                                      dict(point, byteOffset={"start": [shared], "end": 3})]},
                "control": {"branches": shared, "evidence": []}}

        def containers(value):
            if isinstance(value, (dict, list)):
                yield id(value)
                for child in value.values() if isinstance(value, dict) else value:
                    yield from containers(child)

        used = set(containers(data))
        first, second = _detach_facts(data), _detach_facts(data)
        for result in (first, second):
            self.assertEqual(json.dumps(result), json.dumps(data))
            for identity in containers(result):
                self.assertNotIn(identity, used)
                used.add(identity)
        first["flow"]["blocks"][0].append(1)
        self.assertEqual(shared, [])
