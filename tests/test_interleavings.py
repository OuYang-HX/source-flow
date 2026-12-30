"""Only parse inert marker routines. All scheduling happens on numeric annotations."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from importlib.util import find_spec
from itertools import product
import json
import unittest

from evaluation.quality import interleavings as oracle
from jstring import Inspector
from jstring.interleavings import InterleavingContract, _search, describe
from jstring.structure import enclosing


def _args(view, file, target):
    ev = view.evaluator
    return view._ensure_flow(), file, target, view._unit(enclosing(target), ev.language_of(file))


def _bind(row, view=None):
    view = view or Inspector(row["files"])
    obj = row["contract"]
    file, peer = row["file"], obj["peer"]["file"]

    def anchor(name, span):
        node = view.evaluator.exact_node(name, span["start"], span["end"])
        assert node is not None
        return node

    target = anchor(file, row["selected"])
    lanes = tuple(tuple((anchor(name, step), step["action"]) for step in events)
                  for name, events in zip((file, peer), obj["lanes"], strict=True))
    return _args(view, file, target), InterleavingContract(file, target, peer, anchor(peer, obj["peer"]),
                                                           lanes, tuple(obj["initial"]))


def _pair(source, first="east()", second="west()", ext="js"):
    file = "Tile." + ext
    view = Inspector({file: source})

    def spot(needle):
        start = source.encode().index(needle.encode())
        node = view.evaluator.exact_node(file, start, start + len(needle.encode()))
        assert node is not None, needle
        return node

    a, b = spot(first), spot(second)
    contract = InterleavingContract(file, a, file, b, (((a, 0),), ((b, 0),)), ())
    return describe(*_args(view, file, a), contract=contract)


class InterleavingsTests(unittest.TestCase):
    def unknown(self, result):
        self.assertIs(result["complete"], False, result)
        self.assertTrue(result["reasons"])
        self.assertEqual((result["status"], result["order"]), ("unknown", "unknown"))
        for k in ("target", "peer", "states", "transitions"):
            self.assertIsNone(result[k])
        for k in ("assumptions", "waiting", "witnesses", "lanes", "initial"):
            self.assertEqual(result[k], [])

    def test_frozen_observations(self):
        data = oracle.inventory()
        self.assertEqual(len(data["rows"]), 290)
        self.assertEqual(len({oracle._digest(r["files"]) for r in data["rows"]}), 150)
        if find_spec("tree_sitter_arkts") is None:
            for r in data["rows"]:
                if r["language"] == "arkts":
                    continue
                label = data["labels"][r["key"]]
                result = oracle._candidate(Inspector(r["files"]), r)
                self.assertEqual(oracle.classify(r, label, result), "exact" if label else "protected", r["key"])
            return
        run = oracle.measure()
        self.assertEqual(run["grades"], {"exact": 170, "protected": 120})
        self.assertEqual(run["status"], {"finish": 90, "mixed": 40, "blocked": 40})
        self.assertEqual(run["order"], {"before": 20, "after": 40, "both": 90, "unobserved": 20})
        self.assertEqual((run["terminalProofs"], run["waitingProofs"]), (310, 210))

    def test_exhaustive_two_steps_one_token(self):
        def actions(owner, lane, flips):
            held = owner == lane
            seq = []
            for change in flips:
                seq.append(((-1 if held else 1) if change else 0))
                held ^= change
            return tuple(seq)

        for owner in range(3):
            for x, y, w, z, i, j in product((0, 1), repeat=6):
                a, b = actions(owner, 1, (x, y)), actions(owner, 2, (w, z))
                plan = "", (owner,), a, b, i, j, False
                expected = oracle._enumerate(plan)
                result = _search((a, b), (i, j), (owner,))
                for key in ("states", "transitions", "order", "status"):
                    self.assertEqual(result[key], expected[key], plan)
                terminals = []
                for witness in result["witnesses"]:
                    item, maximal = oracle._play(plan, witness["schedule"])
                    self.assertTrue(maximal)
                    terminals.append(item)
                self.assertEqual(sorted(terminals, key=oracle._digest), expected["outcomes"])
                self.assertEqual([w["blocked"][0] for w in result["waiting"]], expected["waiting"])

    def test_maximum_grid_and_caps(self):
        r = oracle._row("javascript", "", (), (0,) * 12, (0,) * 12, 0, 0, False)
        args, contract = _bind(r)
        result = describe(*args, contract=contract)
        self.assertEqual(result["status"], "finish")
        # Two possible orders in every interior cell, one visit history on each axis.
        self.assertEqual(result["states"], 25 + 2 * 12**2)
        self.assertEqual(result["transitions"], 2 * 12 * 13 + 2 * 11 * 12)
        self.assertEqual([len(w["schedule"]) for w in result["witnesses"]], [24, 24])
        self.unknown(describe(*args, contract=replace(contract, initial=(0,) * 5)))
        args, contract = _bind(oracle._row("javascript", "", (), (0,) * 13, (0,), 0, 0, False))
        self.unknown(describe(*args, contract=contract))
        self.unknown(_pair("/*" + " " * 16384 + "*/function a(){east();}function b(){west();}"))

    def test_anchors_and_contract_types(self):
        row = oracle._row("typescript", "", (1,), (-1,), (1,), 0, 0, False)
        args, c = _bind(row)
        other_args, stale = _bind(row)
        self.assertEqual(describe(*args, contract=c)["order"], "before")
        with self.assertRaises(FrozenInstanceError):
            c.file = "Other.ts"
        self.assertNotIn("tintEast", repr(c))
        self.unknown(describe(*args))
        self.unknown(describe(*args[:3], None, contract=c))
        self.unknown(describe(*other_args, contract=c))
        for invalid in (None, {}, stale, replace(c, file="Other.ts"), replace(c, peer_file="Other.ts"),
                        replace(c, node=c.peer), replace(c, peer=stale.peer), replace(c, initial=(True,)),
                        replace(c, initial=(3,)), replace(c, initial=(0,)), replace(c, initial=[1]),
                        replace(c, lanes=(c.lanes[0], ())), replace(c, lanes=(c.lanes[0], stale.lanes[1])),
                        replace(c, lanes=(c.lanes[0], ((c.peer, True),))), replace(c, lanes=tuple(reversed(c.lanes)))):
            with self.subTest(invalid=type(invalid).__name__):
                self.unknown(describe(*args, contract=invalid))

    def test_contract_changes_and_snapshot_updates(self):
        row = oracle._row("javascript", "", (1,), (-1,), (1,), 0, 0, True)
        view = Inspector(row["files"])
        args, c = _bind(row, view)
        first = describe(*args, contract=c)
        saved = deepcopy(first)
        self.assertEqual((first["order"], first["status"]), ("before", "finish"))
        self.assertNotIn("tintEast", json.dumps(first))
        first["lanes"][1][0]["byteOffset"].clear()
        first["witnesses"][0]["schedule"].clear()
        first["waiting"].clear()
        alt = replace(c, initial=(2,), lanes=(((c.node, 1),), ((c.peer, -1),)))
        self.assertEqual(describe(*args, contract=alt)["order"], "after")
        self.assertEqual(describe(*args, contract=c), saved)

        changed = deepcopy(row)
        changed["files"][c.peer_file] = changed["files"][c.peer_file].replace("tintWest", "tintBlue")
        live = view.updated(changed["files"])
        new_args, current = _bind(changed, live)
        self.unknown(describe(*new_args, contract=c))
        self.assertEqual(describe(*new_args, contract=current), saved)
        removed = view.updated({c.file: row["files"][c.file]})
        self.unknown(describe(*_args(removed, c.file, c.node), contract=c))
        self.assertEqual(describe(*args, contract=c), saved)

    def test_statement_boundary_and_body_coverage(self):
        direct = _pair("function a(){east();}function b(){west();}", "east();")
        self.assertEqual((direct["status"], direct["order"]), ("finish", "both"))
        for body in ("if (flag) east();", "while (flag) east();", "return; east();", "east(); return;",
                     "other(); east();", "south(east());", "flag && east();", "try {east();} finally {}",
                     "function inner(){east();}", "east(); if (flag) {west();}"):
            with self.subTest(body=body):
                self.unknown(_pair("function a(){" + body + "}function b(){west();}"))
        for call in ("tile.east()", "east(2)", "east?.()"):
            self.unknown(_pair("function a(){" + call + ";}function b(){west();}", call))
        self.unknown(_pair("async function a(){east();} function b(){west();}"))
        self.unknown(_pair("function a(x){east();}function b(){west();}"))
        self.unknown(_pair("#define TONE 3\nvoid a(void){east();}void b(void){west();}", ext="c"))

    def test_ordinary_signatures_and_cache_eviction(self):
        for ext, source in (
            ("c", "static void a( void ){east();} void b( /* marks */ void ){ west(); }"),
            ("cpp", "inline void a(/* strokes */){east();} void b( ){west();}"),
            ("py", "def a() -> None:\n    east()\n\ndef b():\n    west()\n"),
            ("ts", "export function a(): void {east();} export function b(){west();}"),
        ):
            with self.subTest(lang=ext):
                self.assertEqual(_pair(source, ext=ext)["order"], "both")
        self.unknown(_pair("void a(void *x){east();} void b(void){west();}", ext="c"))
        row = oracle._row("javascript", "", (), (0,), (0,), 0, 0, False)
        files = {f"pages/{i}.js": row["files"][row["file"]] for i in range(33)}
        view = Inspector(files)
        for name in (*files, next(iter(files))):
            row["file"] = row["contract"]["peer"]["file"] = name
            args, contract = _bind(row, view)
            self.assertEqual(describe(*args, contract=contract)["order"], "both")
        self.assertLessEqual(len(view._ensure_flow()._interleaving_units), 64)

    def test_replay_rejects_spurious_proofs(self):
        row = oracle._row("javascript", *oracle._PLANS[2])
        label = oracle._enumerate(oracle._PLANS[2])
        answer = oracle._candidate(Inspector(row["files"]), row)
        self.assertEqual(oracle.classify(row, label, answer), "exact")
        for change, reason in (({"schedule": [2]}, "illegal-step"),
                               ({"progress": [0, 0]}, "wrong-progress")):
            copy = deepcopy(answer)
            copy["witnesses"][0].update(change)
            self.assertEqual(oracle.classify(row, label, copy), reason)
        copy = deepcopy(answer)
        copy["witnesses"].extend(answer["witnesses"])
        self.assertEqual(oracle.classify(row, label, copy), "wrong-terminals")
        copy = deepcopy(answer)
        copy["waiting"].clear()
        self.assertEqual(oracle.classify(row, label, copy), "wrong-waits")


if __name__ == "__main__":
    unittest.main()
