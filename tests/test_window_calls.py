"""Follow a drawing caption through explicitly enabled local crop helpers."""

from unittest import TestCase

from jstring import Inspector, Request
from tests.test_text_windows import ARG, FACT


def drawings(site):
    yield "py", f"""def crop(s, n):
    width = n
    return s[:width]

def draw():
    {site}
"""
    yield "go", f"""package art
func crop(s string, n int) string {{
    width := n
    return s[:width]
}}
func draw() {{ {site} }}
"""
    yield "rs", f"""fn crop(s: &str, n: usize) -> &str {{ return &s[..n]; }}
fn draw() {{ {site}; }}"""
    yield "c", f"""const char *crop(const char *s, int n) {{ return clip(s,n); }}
void draw(void) {{ {site}; }}"""
    yield "cpp", f"""std::string crop(std::string s, int n) {{ return s.substr(0,n); }}
void draw() {{ {site}; }}"""
    yield "java", f"""class Page {{
    static String crop(String s, int n) {{
        int width = n;
        return s.substring(0, width);
    }}
    static void draw() {{ {site}; }}
}}"""
    for ext in ("js", "ts", "tsx", "ets"):
        text, number, void = ("", "", "") if ext == "js" else (": string", ": number", ": void")
        yield ext, f"""function crop(s{text}, n{number}){text} {{
    const width{number} = n;
    return s.slice(0, width);
}}
function draw(){void} {{ {site}; }}"""


class WindowCalls(TestCase):
    def check(self, ext, source, site, expected, lengths=None, *, enabled=True):
        options = dict(ARG)
        if enabled:
            options["helpers"] = "local"
        if ext == "c":
            options["prefix"] = "clip"
        path = "Page." + ext
        start = source.encode().index(site.encode())
        req = Request(path, start, start + len(site.encode()), FACT, options)
        f = Inspector({path: source}).decide(req).answer["facts"][FACT]
        self.assertEqual(f["comparison"], expected, f.get("reasons"))
        if lengths is not None:
            self.assertEqual((f["originalLength"], f["resultLength"], f["omittedUnits"],
                              f["splitBoundary"]), lengths)

    def test_full_and_short_helper_results_require_opt_in(self):
        for n, expected in ((3, "absent"), (2, "present")):
            site = f'emit(crop("ink", {n}))'
            for ext, source in drawings(site):
                with self.subTest(ext=ext, n=n):
                    self.check(ext, source, site, expected, (3, n, 3 - n, False))
                    self.check(ext, source, site, "unknown", enabled=False)

    def test_nested_calls_keep_the_original_length(self):
        site = 'emit(crop(crop("paint", 4), 2))'
        for ext, source in drawings(site):
            with self.subTest(ext=ext):
                self.check(ext, source, site, "present", (5, 2, 3, False))

    def test_forwarder_uses_its_own_local_limit(self):
        site = 'emit(frame("paint", 3))'
        source = f"""def crop(s, n):
    return s[:n]

def frame(s, n):
    width = n - 1
    return crop(s, width)

def draw():
    {site}
"""
        self.check("py", source, site, "present", (5, 2, 3, False))

    def test_helper_retains_character_boundary_information(self):
        site = 'emit(crop("🖌", 1))'
        for ext, source in drawings(site):
            with self.subTest(ext=ext):
                if ext == "rs":
                    self.check(ext, source, site, "unknown")
                elif ext == "py":
                    self.check(ext, source, site, "absent", (1, 1, 0, False))
                else:
                    size = 4 if ext in ("c", "cpp", "go") else 2
                    self.check(ext, source, site, "present", (size, 1, size - 1, True))

    def test_unknown_transform_and_recursive_helper(self):
        site = 'emit(crop("ink", 2))'
        for result in ("blend(s)", "crop(s, n)"):
            with self.subTest(result=result):
                source = f"def crop(s, n):\n    return {result}\n\ndef draw():\n    {site}\n"
                self.check("py", source, site, "unknown")
