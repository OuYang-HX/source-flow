from collections import Counter, defaultdict
import hashlib
import itertools
import json
import re
import unittest

from evaluation.quality import vellum_cases as cases


def canonical(source, variant):
    decl = {
        "short": r"    ([a-z]+) := (.+)",
        "typed": r"    var ([a-z]+) int = (.+)",
        "inferred": r"    var ([a-z]+) = (.+)",
    }
    text, count = re.subn("^" + decl[variant] + "$", r"    \1 := \2", source, flags=re.M)
    assert count == 4
    return text


def replay(text, f, g):
    helpers = {}
    for line in text.splitlines():
        match = re.fullmatch(r"func (\w+)\(x int, y int\) int \{ return (.+) \}", line)
        if match:
            helpers[match[1]] = match[2]
    assert 1 <= len(helpers) <= 3

    def resolve(expr, env):
        if expr in env:
            return env[expr]
        fn, a, b = re.fullmatch(r"([a-z]+)\(([a-z]+), ([a-z]+)\)", expr).groups()
        return resolve(helpers[fn], {"x": env[a], "y": env[b]})

    env = {}
    state = []
    active = True
    for raw in text.split("func draw(f bool, g bool) {\n")[1].splitlines()[:-1]:
        line = raw.strip()
        if line in ("if f {", "if g {"):
            active = f if line == "if f {" else g
        elif line == "}":
            active = True
        elif active:
            if "=" in line:
                name, op, rhs = line.split(" ", 2)
                assert op == ("=" if name in env else ":=")
                if rhs.isdecimal():
                    env[name] = len(state)
                    state.append(0)
                else:
                    env[name] = resolve(rhs, env)
            else:
                action, arg = re.fullmatch(r"(use|finish)\(([a-z]+)\)", line).groups()
                state[env[arg]] = {"use": 2, "finish": 1}[action]
    return state


class VellumTests(unittest.TestCase):
    def setUp(self):
        self.items = cases.frozen()

    def test_contract(self):
        self.assertEqual(len(self.items), 80)
        self.assertEqual(len({r["id"] for r in self.items}), 80)
        self.assertEqual(len({r["source"] for r in self.items}), 80)
        for r in self.items:
            self.assertEqual(set(r), set("id family variant language split group source tickets events target rows".split()))
            self.assertRegex(r["id"], r"^[a-z]+$")
            self.assertEqual(r["language"], "go")
            self.assertTrue(r["source"].startswith("package drawing\n\nfunc use(n int) {}\nfunc finish(n int) {}\n"))

    def test_offsets(self):
        for r in self.items:
            data = r["source"].encode("utf-8")
            self.assertEqual(r["target"], [data.index(b"func draw("), data.rindex(b"}") + 1])
            self.assertEqual(len(r["tickets"]), 2)
            self.assertEqual(r["tickets"], [list(m.span()) for m in re.finditer(rb"(?<!\w)\d+", data)])
            self.assertEqual(r["events"], [list(m.span()) for m in re.finditer(rb"(?<=    )(?:use|finish)\(\w+\)", data)])

    def test_families(self):
        families = defaultdict(list)
        for r in self.items:
            families[r["family"]].append(r)
        groups = Counter()
        for members in families.values():
            self.assertEqual(len({(r["group"], r["split"]) for r in members}), 1)
            first = members[0]
            groups[first["group"], first["split"]] += 1
            if first["group"] == "regular":
                self.assertCountEqual([r["variant"] for r in members], ["short", "typed", "inferred"])
                self.assertEqual(len({canonical(r["source"], r["variant"]) for r in members}), 1)
                for r in members:
                    self.assertEqual(r["rows"], first["rows"])
            else:
                self.assertEqual([r["variant"] for r in members], ["guard"])
                self.assertIsNone(first["rows"])
                self.assertRegex(first["source"], r"a, b | int8 | uint |&[ab]|struct\{")
        self.assertEqual(groups, {("regular", "calibration"): 16, ("regular", "holdout"): 8,
                                  ("protection", "calibration"): 4, ("protection", "holdout"): 4})

    def test_exit_states(self):
        outcomes = defaultdict(set)
        for r in self.items:
            if r["group"] != "regular":
                continue
            text = canonical(r["source"], r["variant"])
            rows = [replay(text, *flags) for flags in itertools.product((False, True), repeat=2)]
            self.assertEqual(rows, r["rows"], r["id"])
            self.assertTrue(all(len(row) == 2 for row in rows))
            good = [2 not in row for row in rows]
            outcomes[r["split"]].add((all(good), any(good)))
        for observed in outcomes.values():
            self.assertEqual(observed, {(True, True), (False, False), (False, True)})

    def test_digests(self):
        self.assertEqual(self.items, cases.frozen())
        reg = cases.registration()
        self.assertEqual(reg["count"], 80)
        for key, fields in [("labels_sha256", {"id", "rows"}), ("input_sha256", set(self.items[0]) - {"rows"})]:
            payload = [{k: r[k] for k in fields} for r in self.items]
            encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
            self.assertEqual(hashlib.sha256(encoded).hexdigest(), reg[key])
