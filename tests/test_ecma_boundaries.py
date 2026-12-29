"""Structural first reads of ECMAScript local writes. Sources are inert text."""
import re
import unittest

from jstring import Inspector


DIALECTS = ("js", "ts", "tsx", "ets")


def _marked(text):
    """Remove @ (selected write), ^ (first read) and ~ (overwriting write)."""
    raw = text.encode("utf-8")
    sites = {"@": [], "^": [], "~": []}
    for removed, match in enumerate(re.finditer(rb"([@^~])(\w+)", raw)):
        sites[match[1].decode()].append((match.start() - removed, match.end() - removed - 1))
    return re.sub(rb"[@^~](?=\w)", b"", raw), sites


def _query(view, file, span, fact="use_paths"):
    return view.at(file, *span, facts=fact)["facts"][fact]


def _span(item):
    return item["byteOffset"]["start"], item["byteOffset"]["end"]


class EcmaBoundaries(unittest.TestCase):
    def check(self, text, expected, *, ext="js", fact="use_paths", exits=False,
              repeats=False, condition=None, allow_unknown=True):
        source, sites = _marked(text)
        selected, = sites["@"]
        file = "drawing." + ext
        row = _query(Inspector({file: source}), file, selected, fact)
        self.assertEqual(row["kind"], "local-write-uses")
        if row["status"] == "unknown" and allow_unknown:
            self.assertFalse(row["complete"])
            self.assertTrue(row["reasons"])
            self.assertIsNone(row["definition"])
            self.assertEqual((row["firstUses"], row["stops"]), ([], []))
            return row

        self.assertEqual(row["status"], expected, row)
        self.assertTrue(row["complete"])
        self.assertFalse(row["reasons"])
        self.assertEqual(_span(row["definition"]), selected)
        self.assertEqual([_span(item) for item in row["firstUses"]], sites["^"])
        for item in row["firstUses"]:
            self.assertEqual(item["slot"], row["definition"]["slot"])
        stops = [item for item in row["stops"] if item["kind"] == "overwrite"]
        self.assertEqual([_span(item) for item in stops], [selected] if repeats else sites["~"])
        self.assertEqual([item["kind"] for item in row["stops"] if item not in stops],
                         ["exit"] if exits else [])
        for item in [row["definition"], *row["firstUses"], *stops]:
            self.assertEqual(item["file"], file)
            self.assertEqual(item["line"], source[:_span(item)[0]].count(b"\n") + 1)
        if condition:
            self.assertRegex(" ".join(row.get("assumptions", ())).lower(), condition)
        return row

    def test_unambiguous_shadow_and_short_circuit(self):
        for ext in DIALECTS:
            for fact in ("uses", "use_paths"):
                with self.subTest(ext=ext, fact=fact):
                    self.check("function plot(){/*颜色*/ let @tone=2; {let tone=1; tone++;}\n"
                               "false && (tone=3); return ^tone;}", "must",
                               ext=ext, fact=fact, allow_unknown=False)

    def test_optional_call_may_skip_arguments(self):
        for ext in DIALECTS:
            with self.subTest(ext=ext, action="read"):
                self.check("function plot(draw){let @size=2; draw?.(^size); return 0;}",
                           "may", ext=ext, exits=True)
            with self.subTest(ext=ext, action="overwrite"):
                self.check("function plot(draw){let @size=2; draw?.(~size=1); return ^size;}",
                           "may", ext=ext)

    def test_uninitialized_lexical_bindings(self):
        # Source order alone cannot establish initialization across switch arms.
        for ext in ("js", "ts"):
            with self.subTest(ext=ext, access="write"):
                self.check("function plot(mode){switch(mode){case 1: let row=1; break;"
                           "case 2: @row=3; return row;}}", "unknown", ext=ext)
            with self.subTest(ext=ext, access="read"):
                self.check("function plot(mode){switch(mode){case 1: let row=1; break;"
                           "default: let @size=2; return row+size;}}", "never", ext=ext, exits=True)
        self.check("function plot(){let @row=row; return row;}", "unknown")

    def test_catch_scoped_var_initializer(self):
        # Annex B.3.4 assigns to the catch parameter. Other settings can abstain.
        with self.subTest(scope="outer"):
            self.check("function plot(){var @row=1; try{throw 0;} catch(row){var row=2;} return ^row;}",
                       "must", condition="handler|exception")
        with self.subTest(scope="catch"):
            self.check("function plot(){var row=1; try{throw 0;} catch(row){var @row=2;} return row;}",
                       "never", exits=True, condition="handler|exception")

    def test_destructuring_reference_precedes_default(self):
        # A member reference is created before deciding whether a default runs.
        for pattern in ("[tiles[{key}]=({write}=2)]", "{{x:tiles[{key}]=({write}=2)}}"):
            with self.subTest(pattern=pattern, select="first"):
                target = pattern.format(key="^col", write="col")
                self.check("function plot(tiles,points){let @col=1; (" + target + "=points); return 0;}",
                           "must", condition="ordinary completion")
            with self.subTest(pattern=pattern, select="default"):
                target = pattern.format(key="col", write="@col")
                self.check("function plot(tiles,points){let col=1; (" + target + "=points); return 0;}",
                           "never", exits=True, condition="ordinary completion")

    def test_arrow_arguments_can_alias_parameters(self):
        # A non-strict script with simple parameters can have mapped arguments.
        self.check("function plot(size){const reset=()=>{arguments[0]=1;};"
                   "@size=2; reset(); return ^size;}", "must", condition="alias|arguments")

    def test_structural_handlers_include_implicit_evaluations(self):
        with self.subTest(step="template conversion"):
            self.check("function plot(style){let @ink=2; try{ `shade ${style} ${^ink}`; }"
                       "catch{return 0;} return 0;}", "may", exits=True, condition="handler|exception")
        # Advancing the iterator can transfer to catch after a completed store.
        with self.subTest(step="next iteration"):
            self.check("function plot(points){let size; try{for(let p of points){@size=1;}}"
                       "catch{return ^size;} return 0;}", "may", exits=True, repeats=True,
                       condition="handler|exception")
        for body in ("for(let p of points){@size=1; break;}", "[@size]=points;"):
            with self.subTest(close=body):
                self.check("function plot(points){let size; try{" + body +
                           "}catch{return ^size;} return 0;}", "may", exits=True,
                           condition="handler|exception")

    def test_single_statement_program_and_trailing_newline(self):
        for text, assumption in (("let @shade=2, sample=^shade;", "source unit"),
                                 ("class Panel { static {let @shade=2; ^shade;} }", None)):
            with self.subTest(text=text):
                pair = [self.check(text + suffix, "must", condition=assumption)
                        for suffix in ("", "\n")]
                self.assertEqual(*pair)

    def test_static_block_budget_is_independent_of_query_order(self):
        file = "palette.js"
        text = "const count=10; class Palette {\n" + "".join(
            f"static {{ let @shade{i}=2; ^shade{i}; }}\n" for i in range(10)) + "}"
        source, sites = _marked(text)

        def walk(order):
            view = Inspector({file: source})
            return {i: _query(view, file, sites["@"][i]) for i in order}

        first = walk(range(10))
        other = walk(reversed(range(10)))
        for i in range(10):
            with self.subTest(block=i):
                self.assertEqual(first[i], other[i])
                if first[i]["complete"]:
                    self.assertEqual(first[i]["status"], "must")
                    self.assertEqual([_span(p) for p in first[i]["firstUses"]], [sites["^"][i]])

    def test_first_read_budget_never_truncates_a_complete_answer(self):
        # The residual exit also occupies one position in the evidence budget.
        for count in (63, 64):
            with self.subTest(count=count):
                self.check("function plot(show){let @size=1;" + "if(show)return ^size;" * count +
                           "return 0;}", "may", exits=True, allow_unknown=count > 63)

    def test_detached_cache_and_changed_snapshot(self):
        file = "plot.js"
        source, sites = _marked("function plot(draw){let @width=3; draw(); return ^width;}")
        view = Inspector({file: source})
        selected, = sites["@"]
        row = _query(view, file, selected)
        self.assertEqual(row["status"], "must")
        self.assertIn("ordinary completion", " ".join(row["assumptions"]))
        row["firstUses"][0]["byteOffset"].clear()
        row["assumptions"].clear()
        changed = view.updated({file: source.replace(b"return width;", b"return 0;")})
        self.assertEqual(_query(changed, file, selected)["status"], "never")
        again = _query(view, file, selected)
        self.assertIn("ordinary completion", " ".join(again["assumptions"]))
        self.assertEqual(_span(again["firstUses"][0]), sites["^"][0])
