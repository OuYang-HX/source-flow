"""Tests for a pinned name table. No Go installation, archive or network required."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch

from evaluation.quality import go_packages as generator
from jstring import go_packages
from jstring.go_packages import import_name, standard_name


class GoPackagesTest(unittest.TestCase):
    def test_full_table_metadata_and_immutability(self):
        self.assertEqual(go_packages.GO_RELEASE, generator.RELEASE)
        self.assertEqual(go_packages.SOURCE_SHA256, generator.ARCHIVE_SHA256)
        table = go_packages._NAMES
        self.assertEqual(len(table), 189)
        self.assertEqual(sorted(table), list(table))
        rows = bytearray()
        for path, declared in table.items():
            self.assertEqual(standard_name(path), declared)
            self.assertEqual(import_name(path), declared)
            self.assertEqual(import_name(path, "panel"), "panel")
            self.assertFalse(set(path.split("/")) & {"internal", "cmd", "testdata", "vendor"})
            rows.extend(f"{path}\t{declared}\n".encode("ascii"))
        digest = sha256(rows).hexdigest()
        self.assertEqual(digest, "9bd5d5e7a4b71c6929bfa0823c8a739987ebdcda788e1d5732b53cd7aa9c7d67")
        self.assertEqual(digest, go_packages.TABLE_SHA256)
        with self.assertRaises(TypeError):
            table["layout"] = "layout"

    def test_declared_names_not_path_components(self):
        self.assertEqual(standard_name("math/rand/v2"), "rand")
        self.assertEqual(standard_name("encoding/json/v2"), "json")
        self.assertEqual(standard_name("archive/zip"), "zip")
        self.assertEqual(standard_name("time/tzdata"), "tzdata")
        self.assertEqual(standard_name("unsafe"), "unsafe")
        self.assertEqual(standard_name("syscall/js"), "js")
        self.assertIsNone(standard_name("text/template/v2"))

    def test_exact_paths_only(self):
        for path in ("", "/fmt", "fmt/", "./fmt", "../fmt", "fmt\n", "fmt ", "FMT", "ｆｍｔ",
                     "archive", "builtin", "C", "command-line-arguments", "cmd/go", "internal/abi",
                     "net/http/internal", "vendor/example/ui", "example.org/ui/fmt", "fmt@latest",
                     "net//http", "net/./http", "net/../fmt", "net\\http", '"fmt"', "\x60fmt\x60",
                     r"\x66mt", r"net\u002fhttp", "x" * 129, None, [], b"fmt"):
            self.assertIsNone(standard_name(path))
            self.assertIsNone(import_name(path, "valid"))

    def test_simple_explicit_aliases(self):
        for alias in ("draw", "Fmt2", "_palette", "len"):
            self.assertEqual(import_name("encoding/json/v2", alias), alias)
        for alias in ("", ".", "_", "init", "128a", "x.y", "x y", "x/y", "a\\b", "页", "z" * 257, 2, []):
            self.assertIsNone(import_name("fmt", alias))
        for keyword in go_packages._KEYWORDS:
            self.assertIsNone(import_name("fmt", keyword))
        self.assertEqual(len(go_packages._KEYWORDS), 25)


class GoPackageGeneratorTest(unittest.TestCase):
    def test_source_filename_selection(self):
        self.assertEqual(generator._package_path("go/src/ui/form/view_windows.go"), "ui/form")
        for path in ("go/src/builtin/builtin.go", "go/src/ui/internal/item/a.go", "go/src/ui/testdata/a.go",
                     "go/src/ui/Example_test.go", "go/src/ui/_private.go", "go/src/.old/file.go",
                     "go/src/ui/vendor/items/one.go", "go/src/cmd/print/one.go", "go/src/ui/layout.s",
                     "go/src/../other/page.go", "go/src/example.org/view/b.go", "/go/src/u/main.go"):
            self.assertIsNone(generator._package_path(path))

    def test_clause_stops_before_body(self):
        prefix = (b"\xef\xbb\xbf// license\n/*\npackage misleading\n*/\n"
                  b"//go:build linux\n\npackage layout // name\n")
        stream = BytesIO(prefix + b"another unrelated line\n")
        self.assertEqual(generator._header(stream), ("layout", False))
        self.assertEqual(stream.tell(), len(prefix))

    def test_exact_ignore_and_uncertainty(self):
        for marker in (b"//go:build ignore", b"// +build ignore"):
            source = BytesIO(marker + b"\n\npackage main\n")
            self.assertEqual(generator._header(source), ("main", True))
        for malformed in (b"", b"// header\n", b"/* package foo", b"package 4b\n",
                          b"package left right\n", b"//" + b" " * 65536 + b"\npackage x\n"):
            self.assertEqual(generator._header(BytesIO(malformed)), (None, False))

    def test_distinct_conditional_names_are_not_resolved(self):
        def declarations(right):
            sources = (b"//go:build windows\n\npackage labels\n",
                       b"//go:build !windows\n\npackage " + right + b"\n")
            return {generator._header(BytesIO(source))[0] for source in sources}

        self.assertIsNone(generator._stable(declarations(b"colors")))
        self.assertEqual(generator._stable(declarations(b"labels")), "labels")
        for names in (set(), {"main"}, {"_"}, {None}, {"labels", None}):
            self.assertIsNone(generator._stable(names))

    def test_bad_digest_stops_before_tar_processing(self):
        with patch.object(Path, "open", return_value=BytesIO(b"not an archive")):
            with patch.object(generator.tarfile, "open") as reader:
                with self.assertRaisesRegex(ValueError, "pinned"):
                    generator.collect(Path("stand-in"))
                reader.assert_not_called()

    def test_generated_section_is_deterministic(self):
        template = "before\n" + generator._START + "old\n" + generator._END + "after\n"
        table = {"ui/views": "layout", "labels": "labels"}
        result = generator.render(template, table)
        self.assertEqual(result, generator.render(result, dict(reversed(list(table.items())))))
        self.assertTrue(result.startswith("before\n"))
        self.assertTrue(result.endswith("after\n"))
        with self.assertRaises(ValueError):
            generator.render("unmarked", table)


if __name__ == "__main__":
    unittest.main()
