"""Teaching DDL snapshots only. No database connection or SQL execution."""
from copy import deepcopy
import json
import unittest

from evaluation.quality import sql_indexes as protocol
from jstring import Inspector
from jstring.dataflow import DataFlow
from jstring.sql_indexes import IndexContract, describe
from jstring.structure import enclosing
from jstring.typed_calls import TypedCalls


_FILE = "Canvas.sql"
_TABLE = "CREATE TABLE tiles (width INT, thickness INTEGER);"
_INDEX = "CREATE INDEX one_size ON tiles (width);"
_PAIR = _TABLE + "\n" + _INDEX


def _select(source, text="tiles", *, last=False, extra=None):
    view = Inspector({_FILE: source, **(extra or {})})
    ev = view.evaluator
    raw = source.encode()
    start = (raw.rindex if last else raw.index)(text.encode())
    node = ev.exact_node(_FILE, start, start + len(text.encode()))
    assert node is not None, ev.source_error(_FILE)
    flow = DataFlow(ev, TypedCalls(ev, unit_for=view._unit), view._unit)
    return flow, _FILE, node, view._unit(enclosing(node), "sql")


class IndexDeclarations(unittest.TestCase):
    def unknown(self, result):
        self.assertIs(result["complete"], False)
        self.assertTrue(result["reasons"])
        self.assertEqual(result, dict(complete=False, reasons=result["reasons"], assumptions=[],
                                      kind="unknown", evidence=[]))

    def test_interleaved_tables_exact_name_and_target_evidence(self):
        sql = ("-- 色板\nCREATE TABLE strip (width INT);\n" + _PAIR +
               "\nCREATE INDEX size_strip ON strip (width);"
               "\nCREATE UNIQUE INDEX two_sizes ON TILES (thickness DESC, width ASC);")
        output = describe(*_select(sql))
        self.assertTrue(output["complete"])
        self.assertEqual(output["count"], 2)
        self.assertNotIn("comparison", output)
        sites = output["evidence"]
        self.assertEqual([e["statement"] for e in sites], [2, 3, 5])
        self.assertEqual([e["role"] for e in sites], ["table", "index", "index"])
        self.assertEqual([e["unique"] for e in sites[1:]], [False, True])
        self.assertEqual(output["byteOffset"], sites[0]["byteOffset"])

        def text(spot):
            self.assertEqual(spot["file"], _FILE)
            start, end = (spot["byteOffset"][k] for k in ("start", "end"))
            self.assertEqual(spot["line"], sql.encode()[:start].count(b"\n") + 1)
            return sql.encode()[start:end].decode()

        self.assertEqual([text(e) for e in sites], ["tiles", "one_size", "two_sizes"])
        self.assertEqual([text(e["target"]) for e in sites[1:]], ["tiles", "TILES"])
        for secret in ("tiles", "one_size", "two_sizes", "width", "thickness", "色板"):
            self.assertNotIn(secret, json.dumps(output, ensure_ascii=False))

    def test_only_explicit_named_indexes_and_this_file(self):
        ddl = ("CREATE TABLE tiles (width INTEGER PRIMARY KEY, thickness TEXT UNIQUE);"
               "\n/* CREATE INDEX draft ON tiles (width); */")
        fact = describe(*_select(ddl, extra={"Other.sql": _PAIR}))
        self.assertTrue(fact["complete"])
        self.assertEqual(fact["count"], 0)
        self.assertEqual(len(fact["evidence"]), 1)
        constrained = "CREATE TABLE tiles (width INT, thickness INT, PRIMARY KEY(width, thickness));"
        self.assertEqual(describe(*_select(constrained + _INDEX))["count"], 1)

    def test_schema_namespace_and_case(self):
        ddl = ("CREATE TABLE ui.tiles (width INT); CREATE TABLE sheet.tiles (width INT);"
               "CREATE INDEX siz ON Sheet.tiles (width); CREATE INDEX SIZ ON UI.TiLeS (WIDTH);")
        result = describe(*_select(ddl))
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["evidence"][1]["statement"], 4)
        self.assertIn("explicit schema names", result["assumptions"])
        self.unknown(describe(*_select(ddl, "ui")))
        self.unknown(describe(*_select(ddl.replace("UI.TiLeS", "TiLeS"))))

    def test_binding_order_and_namespaces(self):
        for ddl in (
            _INDEX + _TABLE,
            _TABLE + _TABLE,
            _PAIR + _INDEX,
            _PAIR + "CREATE TABLE one_size (thickness INTEGER);",
            _TABLE + "CREATE INDEX tiles ON tiles (thickness);",
            _TABLE + "CREATE INDEX boxes ON tiles (height);",
            _TABLE + "CREATE INDEX boxes ON tiles (width,WIDTH);",
            _TABLE + "CREATE INDEX boxes ON missing (width);",
            _TABLE + "CREATE TABLE other (width INT, WIDTH BIGINT);",
            _TABLE + "CREATE TABLE ui.other (width INT);",
            _TABLE + 'CREATE INDEX "bySize" ON tiles (width);',
            _TABLE + "CREATE INDEX " + "z" * 64 + " ON tiles (width);",
        ):
            with self.subTest(ddl=ddl):
                self.unknown(describe(*_select(ddl)))

    def test_non_declarations_never_yield_a_partial_count(self):
        for ddl in (
            _TABLE.replace("TABLE ", "TABLE IF NOT EXISTS ") + _INDEX,
            _TABLE + _INDEX.replace("INDEX ", "INDEX IF NOT EXISTS "),
            _TABLE + "CREATE INDEX extra ON tiles (width) WHERE width > 0;",
            _TABLE + "CREATE INDEX extra ON tiles ((width + 1));",
            _PAIR + "DROP INDEX one_size;",
            _PAIR + "ALTER TABLE tiles RENAME TO strips;",
            _PAIR + "SELECT 'CREATE INDEX unseen ON tiles (width)';",
            _PAIR + "CREATE TABLE strips (length INT DEFAULT 1);",
            _PAIR + "CREATE TABLE strips (length INT /* note */);",
            _PAIR + "/* outer /* inner */",
        ):
            with self.subTest(ddl=ddl):
                self.unknown(describe(*_select(ddl)))

    def test_node_identity_and_binding(self):
        for spelling in ("width", "one_size", "tiles"):
            self.unknown(describe(*_select(_PAIR, spelling, last=True)))
        flow, file, node, unit = _select(_PAIR)
        other = _select(_PAIR)
        self.unknown(describe(flow, file, other[2], unit))
        self.unknown(describe(flow, file, node, other[3]))
        self.unknown(describe(flow, "Other.sql", node, unit))
        self.unknown(describe(flow, file, None, unit))
        self.unknown(describe(flow, file, node, None))

    def test_explicit_contract_is_inclusive_and_snapshot_bound(self):
        ctx = _select(_PAIR)
        for rows, limit, answer in ((9998, 0, "below-size"), (9999, 0, "over-limit"),
                                    (9999, 1, "within-limit"), (10000, 2, "within-limit")):
            contract = IndexContract(_FILE, ctx[2], rows, 9999, limit)
            fact = describe(*ctx, contract=contract)
            self.assertEqual(fact["comparison"], answer)
            self.assertEqual(fact["count"], 1)
            self.assertNotIn(str(rows), json.dumps(fact))
        for bad in [IndexContract(_FILE, _select(_PAIR)[2], 1, 1, 0),
                    IndexContract(_FILE, ctx[3].node, 1, 1, 0),
                    IndexContract("Wrong.sql", ctx[2], 1, 1, 0), {}]:
            self.unknown(describe(*ctx, contract=bad))
        for values in ((-1, 1, 0), (1, 0, 1), (1, 1, -1), (1, 1, True), (1, 1.0, 1), (2**53, 1, 1)):
            self.unknown(describe(*ctx, contract=IndexContract(_FILE, ctx[2], *values)))

    def test_source_tree_and_statement_caps(self):
        single = _TABLE.rjust(16384)
        self.assertEqual(describe(*_select(single))["count"], 0)
        self.unknown(describe(*_select(" " + single)))
        items = [_INDEX.replace("one_size", f"s{i}") for i in range(64)]
        self.assertEqual(describe(*_select(_TABLE + "".join(items[:-1])))["count"], 63)
        self.unknown(describe(*_select(_TABLE + "".join(items))))
        cols = [f"c{i}" for i in range(16)]
        sql = "CREATE TABLE tiles (" + ",".join(f"{c} INT" for c in cols) + ");"
        keys = ",".join(f"{c} DESC" for c in cols)
        sql += "".join(f"CREATE INDEX k{i} ON tiles ({keys});" for i in range(63))
        ctx = _select(sql)
        self.assertLess(len(sql), 16384)
        self.assertGreater(ctx[3].node.descendant_count, 4096)
        self.unknown(describe(*ctx))


class IndexProtocol(unittest.TestCase):
    def test_frozen_teaching_denominators(self):
        inputs, labels = protocol.freeze()
        self.assertEqual((protocol.digest(inputs), protocol.digest(labels)), (protocol.INPUTS, protocol.LABELS))
        stats = protocol.summary(inputs, labels)
        self.assertEqual((len(inputs), stats["distinctSources"]), (130, 74))
        self.assertEqual(stats["expected"], {"unknown": 70, "count": 21, "over-limit": 13,
                                            "within-limit": 13, "below-size": 13})
        self.assertEqual(sum(x["expected"]["count"] for x in labels if x["expected"]), 141)
        with self.assertRaises(ValueError):
            protocol.score(labels, {"inputs": protocol.INPUTS, "rows": []})

    def test_score_keeps_absent_misaligned_and_reordered_answers(self):
        _, labels = protocol.freeze()
        expected = next(x["expected"] for x in labels if x["expected"] and x["expected"]["count"] == 2)
        actual = deepcopy(expected)
        actual["evidence"].reverse()
        self.assertEqual(protocol.project(expected, dict(answer=actual)), "misordered")
        actual["evidence"].reverse()
        actual["evidence"][1]["target"]["byteOffset"]["end"] += 1
        self.assertEqual(protocol.project(expected, dict(answer=actual)), "misplaced")
        self.assertEqual(protocol.project(None, dict(missing="no-exact-node")), "unavailable")
        self.assertEqual(protocol.project(None, dict(answer=actual)), "unexpected")
        self.assertEqual(protocol.project(expected, dict(answer=dict(expected, count=True))), "wrong-count")
        self.assertEqual(protocol.project(None, dict(answer=dict(complete=False))), "invalid")


if __name__ == "__main__":
    unittest.main()
