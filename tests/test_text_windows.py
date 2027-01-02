"""Length units and prefix boundaries for drawing captions."""

from unittest import TestCase

from jstring import Inspector, Request


FACT = "text_window"
ARG = dict(expect="complete", argument=0)
SQL = dict(expect="complete", dialect="sqlite")


def drawings(text, limit):
    yield "py", f'def draw():\n    a = "{text}"\n    ', f"a[:{limit}]", "\n"
    java = f'class Page {{ static void draw() {{ String a = "{text}"; '
    yield "java", java, f"a.substring(0, {limit})", "; } }"
    yield "go", f'package art\nfunc draw() {{\n    a := "{text}"\n    ', f"a[:{limit}]", "\n}\n"
    yield "rs", f'fn draw() {{ let a = "{text}"; ', f"&a[..{limit}]", "; }"
    yield "c", f'void draw(void) {{ const char *a = "{text}"; ', f"clip(a, {limit})", "; }"
    yield "cpp", f'void draw() {{ std::string a = "{text}"; ', f"a.substr(0, {limit})", "; }"
    for ext in ("js", "ts", "tsx", "ets"):
        void, kind = ("", "") if ext == "js" else (": void", ": string")
        head = f'function draw(){void} {{ const a{kind} = "{text}"; '
        for method in ("slice", "substring"):
            yield ext, head, f"a.{method}(0, {limit})", "; }"


class TextWindows(TestCase):
    def check(self, ext, source, site, expected, lengths=None):
        options = SQL if ext == "sql" else dict(ARG, prefix="clip") if ext == "c" else ARG
        path = "Page." + ext
        start = source.encode().index(site.encode())
        req = Request(path, start, start + len(site.encode()), FACT, options)
        fact = Inspector({path: source}).decide(req).answer["facts"][FACT]
        self.assertEqual(fact["comparison"], expected, fact.get("reasons"))
        if lengths is not None:
            self.assertEqual((fact["originalLength"], fact["resultLength"]), lengths)

    def test_full_and_short_ascii_prefixes(self):
        for limit, expected in ((3, "absent"), (2, "present")):
            for ext, head, expr, tail in drawings("ink", limit):
                with self.subTest(ext=ext, expr=expr):
                    site = f"emit({expr})"
                    self.check(ext, head + site + tail, site, expected, (3, limit))

    def test_one_visible_symbol_has_different_storage_lengths(self):
        # The brush occupies one code point, two UTF-16 units or four UTF-8 bytes.
        for ext, head, expr, tail in drawings("a🖌", 1):
            with self.subTest(ext=ext, expr=expr):
                size = 2 if ext == "py" else 5 if ext in ("rs", "c", "cpp", "go") else 3
                site = f"emit({expr})"
                self.check(ext, head + site + tail, site, "present", (size, 1))

    def test_cut_inside_a_symbol(self):
        for ext, head, expr, tail in drawings("🖌", 1):
            with self.subTest(ext=ext, expr=expr):
                site = f"emit({expr})"
                if ext == "rs":
                    self.check(ext, head + site + tail, site, "unknown")
                elif ext == "py":
                    self.check(ext, head + site + tail, site, "absent", (1, 1))
                else:
                    size = 4 if ext in ("c", "cpp", "go") else 2
                    self.check(ext, head + site + tail, site, "present", (size, 1))

    def test_out_of_range_limits_clamp_only_where_defined(self):
        for ext, head, expr, tail in drawings("ink", 5):
            if ext == "c":
                continue
            with self.subTest(ext=ext, expr=expr):
                site = f"emit({expr})"
                if ext in ("java", "go", "rs"):
                    self.check(ext, head + site + tail, site, "unknown")
                else:
                    self.check(ext, head + site + tail, site, "absent", (3, 3))

    def test_local_copy_and_computed_limit(self):
        site = "emit(a[:n])"
        source = 'def draw():\n    label = "ink"\n    a = label\n    n = 1 + 1\n    ' + site + "\n"
        self.check("py", source, site, "present", (3, 2))
        self.check("py", source.replace("1 + 1", "1 + 2"), site, "absent", (3, 3))

    def test_unsupported_python_limits(self):
        for expr in ("a[:-1]", "a[:2:2]", "a[:width()]"):
            with self.subTest(expr=expr):
                site = f"emit({expr})"
                self.check("py", 'def draw():\n    a = "ink"\n    ' + site + "\n", site, "unknown")

    def test_sqlite_invocation_counts_code_points(self):
        for expr, expected, lengths in (
            ("substr('ink',1,2)", "present", (3, 2)),
            ("substr('🖌蓝',1,1)", "present", (2, 1)),
            ("substr('🖌蓝',1,2)", "absent", (2, 2)),
            ("substr('ink',1,7)", "absent", (3, 3)),
            ("substr('ink',1,width())", "unknown", None),
        ):
            with self.subTest(expr=expr):
                self.check("sql", f"SELECT {expr};", expr, expected, lengths)
