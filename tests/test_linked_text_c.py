"""Read-only drawing titles passed across C and C++ translation units."""
from unittest import TestCase

from tests.test_linked_text_imports import observe


HEADERS = {"c": "art.h", "cpp": "art.hpp"}
EMIT = "void emit(const char *word);\n"
BADGE = "const char *badge(const char *word);\n"
PAINT = "void paint(const char *title);\n"
HELPER = "const char *badge(const char *word) { const char *ink = word; return ink; }"
PANEL = "void paint(const char *title) { emit(badge(title)); }"


def drawing(ext, *, opened=False, header=True):
    name = HEADERS[ext]
    include = f'#include "{name}"\n'
    board = 'void draw(const char *tone) { paint(tone); }' if opened else 'void draw(void) { paint("rose"); }'
    files = {
        "art/panel." + ext: (include if header else EMIT + BADGE) + PANEL,
        "art/ribbon." + ext: (include if header else "") + HELPER,
        "art/board." + ext: (include if header else PAINT) + board,
    }
    if header:
        files["art/" + name] = EMIT + BADGE + PAINT
    return files


class LinkedTextC(TestCase):
    def test_shared_header_and_visible_prototypes(self):
        for ext in HEADERS:
            for header in (True, False):
                for opened, expected in ((False, "literal-only"), (True, "parameter-component")):
                    with self.subTest(ext=ext, header=header, opened=opened):
                        files = drawing(ext, opened=opened, header=header)
                        self.assertEqual(observe(files, ext), expected)

    def test_other_use_of_badge_does_not_supply_the_selected_return(self):
        for ext in HEADERS:
            with self.subTest(ext=ext):
                files = drawing(ext, opened=True)
                files["art/board." + ext] += '\nvoid frame(void) { emit(badge("blue")); }'
                self.assertEqual(observe(files, ext), "parameter-component")

    def test_missing_or_incompatible_definition(self):
        for ext in HEADERS:
            key = "art/ribbon." + ext
            for replacement in (None, HELPER.replace("*word)", "*word, const char *rim)"),
                                HELPER.replace("const char *word", "char *word"),
                                "#define ink shade\n" + HELPER, "static " + HELPER):
                with self.subTest(ext=ext, helper=replacement):
                    files = drawing(ext, header=False)
                    if replacement is None:
                        del files[key]
                    else:
                        files[key] = replacement
                    self.assertEqual(observe(files, ext), "unknown")

    def test_missing_header_and_late_declaration(self):
        for ext, name in HEADERS.items():
            with self.subTest(ext=ext):
                files = drawing(ext)
                del files["art/" + name]
                self.assertEqual(observe(files, ext), "unknown")
                files = drawing(ext, header=False)
                files["art/panel." + ext] = EMIT + PANEL + "\n" + BADGE
                self.assertEqual(observe(files, ext), "unknown")

    def test_matching_writable_pointer_signatures_are_still_unsupported(self):
        for ext in HEADERS:
            with self.subTest(ext=ext):
                files = {path: source.replace("const char *", "char *")
                         for path, source in drawing(ext, opened=True).items()}
                self.assertEqual(observe(files, ext), "unknown")
