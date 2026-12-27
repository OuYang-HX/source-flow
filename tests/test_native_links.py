"""Cross-file expression tests use explicit in-memory UI labels."""
from __future__ import annotations

import importlib
import re
import unittest

from tree_sitter import Language, Parser

from jstring.native import Index


def values(lang, file, marked, others):
    raw = bytearray()
    spans = []
    for i, part in enumerate(re.split("[«»]", marked)):
        start = len(raw)
        raw.extend(part.encode())
        if i % 2:
            spans.append((start, len(raw)))
    module = importlib.import_module("tree_sitter_" + lang)
    parser = Parser(Language(module.language()))
    roots = {file: parser.parse(bytes(raw)).root_node}
    languages = {file: lang}
    for key, source in others.items():
        languages[key] = lang
        if source is not None:
            roots[key] = parser.parse(source.encode()).root_node
    for root in roots.values():
        if root.has_error:
            raise AssertionError(str(root))
    targets = []
    for start, end in spans:
        node = roots[file].named_descendant_for_byte_range(start, end)
        assert (node.start_byte, node.end_byte) == (start, end)
        targets.append(node)
    results = Index(roots, languages).evaluate(file, targets)
    return [results[t].values for t in targets]


GO = '''package ui
    const TITLE = PREFIX + "报"
    func frame(s string) string {return "[" + s + "]"}
    func join(s, t string) string {return frame(s + t)}
    func cycle() string {return cycle()}
'''
RUST = '''pub const TITLE: &str = "简报";
    pub fn frame(s: &str) -> &str {s}
    pub fn headline() -> &'static str {return TITLE;}
    const HIDDEN: &str = "hidden";'''
HEADER = '''#pragma once
    static const char TITLE[] = "简报";
    static const char *const TIP = "next";
    static const char *mutableTitle = "old";
    static inline const char *frame(const char *s) { return s; }
'''


class LinkTests(unittest.TestCase):
    def test_go_package_and_callsite_cache(self):
        src = '''package ui
        func draw(input string) {
            caption(«frame(TITLE)»)
            caption(«frame("other")»)
            caption(«frame(input)»)
            caption(«join(PREFIX, "讯")»)
            caption(«cycle()»)
        }'''
        self.assertEqual(values("go", "ui/a.go", src, {
            "ui/title.go": GO, "ui/prefix.go": 'package ui\nconst PREFIX = "简"\n',
            "other/title.go": GO, "ui/different.go": 'package labels\nconst PREFIX = "wrong"\n'
        }), [("[简报]",), ("[other]",), (), ("[简讯]",), ()])

    def test_go_duplicate_and_missing_file(self):
        src = 'package ui\nfunc draw(){caption(«frame("abc")»)}'
        for sources in [{}, {"label.go": GO, "copy.go": GO}, {"label.go": GO, "bad.go": None}]:
            self.assertEqual(values("go", "a.go", src, sources), [()])

    def test_go_shadow_and_assignment(self):
        src = '''package ui
        func draw(frame func(string)string, TITLE string) {
            caption(«frame("x")»)
            caption(«TITLE»)
            TITLE = "reset"
            caption(«TITLE»)
        }'''
        self.assertEqual(values("go", "a.go", src, {"title.go": GO}), [(), (), ("reset",)])

    def test_go_finite_arguments_and_cycles(self):
        src = '''package ui
        func draw(flag bool){
            title := "day"
            if flag { title = "night" }
            caption(«frame(title)»)
            caption(«A»)
        }'''
        self.assertEqual(values("go", "a.go", src, {"title.go": GO,
            "a1.go": "package ui\nconst A = B\n", "b1.go": "package ui\nconst B = A\n"
        }), [("[night]", "[day]"), ()])

    def test_c_relative_include_and_scope(self):
        src = '''#include "../labels/title.h"
        void draw(void) {
            caption(«frame(TITLE)»);
            caption(«TIP»);
            caption(«mutableTitle»);
            const char *TITLE = "local";
            caption(«frame(TITLE)»);
        }'''
        self.assertEqual(values("c", "ui/a.c", src, {
            "labels/title.h": HEADER, "ui/title.h": HEADER
        }), [("简报",), ("next",), (), ("local",)])

    def test_c_missing_include_ambiguous_or_cycle(self):
        src = '#include "label.h"\nvoid draw(void){caption(«TITLE»);}'
        for sources in [{"other.h": HEADER}, {"label.h": HEADER, "./label.h": HEADER},
                        {"label.h": '#include "label.h"\n' + HEADER}, {"label.h": None},
                        {"label.h": '#define TITLE "hello"\n' + HEADER}]:
            with self.subTest(sources=sources):
                self.assertEqual(values("c", "a.c", src, sources), [()])

    def test_header_guards(self):
        src = '#include "labels.h"\nvoid draw(void){caption(«TITLE»);}'
        header = '#ifndef LABELS_H\n#define LABELS_H\nstatic const char TITLE[]="yes";\n#endif\n'
        self.assertEqual(values("c", "a.c", src, {"labels.h": header}), [("yes",)])
        self.assertEqual(values("cpp", "a.cpp", src, {"labels.h": header}), [("yes",)])
        for bad in [
            header.replace("#ifndef", "#ifdef"),
            header.replace("#define LABELS_H", "#define OTHER"),
            header.replace("#define LABELS_H", "#define LABELS_H 1"),
            header.replace("#endif", "#else\n#endif"),
            header.replace("#endif", "#define OTHER\n#endif"),
            header + 'static const char AFTER[]="after";\n',
        ]:
            with self.subTest(header=bad):
                self.assertEqual(values("c", "a.c", src, {"labels.h": bad}), [()])
        src = '#include "other.h"\n' + src
        self.assertEqual(values("c", "a.c", src, {"labels.h": header,
            "other.h": header.replace("TITLE", "OTHER")}), [()])

    def test_direct_header_query(self):
        src = '#pragma once\nstatic inline const char *caption(void){return «"yes"»;}'
        self.assertEqual(values("c", "labels.h", src, {}), [("yes",)])

    def test_cpp_nested_includes_and_functions(self):
        src = '''#include "labels.hpp"
        void draw(){
            caption(«frame(TITLE)»);
            auto title = heading();
            caption(«title»);
        }'''
        self.assertEqual(values("cpp", "app.cpp", src, {
            "base.hpp": 'inline constexpr auto TITLE = "简报";',
            "labels.hpp": '''#include <string>
                #include "base.hpp"
                inline std::string frame(const std::string& s){ return "[" + s + "]"; }
                inline std::string heading() {return frame(TITLE);}'''
        }), [("[简报]",), ("[简报]",)])

    def test_cpp_overload_does_not_pick_first(self):
        src = '#include "labels.hpp"\nvoid draw(){auto title = frame("A"); caption(«title»);}'
        self.assertEqual(values("cpp", "app.cpp", src, {"labels.hpp":
            '''inline std::string frame(std::string s){ return s; }
               inline std::string frame(int s){return "wrong";}'''}), [()])
        self.assertEqual(values("cpp", "app.cpp", src, {"labels.hpp":
            '''inline std::string frame(std::string s){ return s; }
               template<typename T> std::string frame(T s){return "other";}'''}), [()])

    def test_cpp_local_reference_shadows_header(self):
        src = '#include "labels.h"\nvoid draw(){auto& TITLE = read(); caption(«TITLE»);}'
        self.assertEqual(values("cpp", "app.cpp", src, {"labels.h": HEADER}), [()])

    def test_rust_module_and_grouped_use(self):
        src = '''mod label;
            use label::{TITLE, frame as show};
            use crate::label::headline;
            fn draw(input: &str){
                caption(«label::TITLE»);
                caption(«crate::label::TITLE»);
                caption(«show(TITLE)»);
                caption(«label::frame("other")»);
                caption(«headline()»);
                caption(«label::HIDDEN»);
                caption(«show(input)»);
            }'''
        for key in ("label.rs", "label/mod.rs"):
            self.assertEqual(values("rust", "main.rs", src, {key: RUST}),
                             [("简报",), ("简报",), ("简报",), ("other",), ("简报",), (), ()])

    def test_rust_missing_ambiguous_or_path_override(self):
        src = 'mod label; fn draw(){caption(«label::TITLE»);}'
        for sources in [{}, {"label.rs": RUST, "label/mod.rs": RUST}, {"label.rs": None}]:
            self.assertEqual(values("rust", "main.rs", src, sources), [()])
        self.assertEqual(values("rust", "main.rs", '#[path = "x.rs"] ' + src, {"label.rs": RUST}), [()])

    def test_rust_shadowed_wrapper(self):
        src = '''mod label;
            use label::frame;
            fn draw(frame: fn(&str)->&str){caption(«frame("x")»);}'''
        self.assertEqual(values("rust", "main.rs", src, {"label.rs": RUST}), [()])
        src = '''mod label; use label::frame;
            fn draw(){let (frame, x) = other(); caption(«frame("x")»);}'''
        self.assertEqual(values("rust", "main.rs", src, {"label.rs": RUST}), [()])

    def test_rust_submodule_uses_own_directory(self):
        src = 'mod label; fn draw(){caption(«label::TITLE»);}'
        others = {"main.rs": "mod screen;", "label.rs": RUST}
        self.assertEqual(values("rust", "screen.rs", src, others), [()])
        others["screen/label.rs"] = RUST.replace("简报", "子模块")
        self.assertEqual(values("rust", "screen.rs", src, others), [("子模块",)])
