"""Catch-only names must not turn into ordinary parameters or stable values."""
from unittest import TestCase
from tests.test_bindings import locate


class CatchBindings(TestCase):
    def test_inner_name_does_not_escape(self):
        for lang,src in [
            ("javascript","function draw(width){try {} catch (width) { pen(width); } pen(width);}"),
            ("typescript","function draw(width:number){try {} catch(width: unknown) { pen(width); } pen(width);}"),
            ("cpp","void draw(int width){try {} catch(int width){ pen(width); } pen(width);}")]:
            with self.subTest(lang=lang):
                index,last = locate(src,lang)
                self.assertFalse(index.issues)
                outer,inner = index.references()
                self.assertEqual([outer[1],inner[1]],["parameter","local"])
                self.assertEqual(outer[2],(last,))
                self.assertEqual(len(inner[2]),1)
                self.assertIsNone(index.initializer(inner[2][0]))
                self.assertFalse(index.unchanged_parameter(inner[2][0]))

    def test_no_handler_variable_and_simple_java_name(self):
        for lang,src in [
            ("javascript","function draw(){try {} catch { let width = 1; }}"),
            ("cpp","void draw(){try {} catch(...){ int width=1; }}"),
            ("java","class Drawing {void draw(){try {} catch(RuntimeException width){ pen(width); }}}")]:
            index,node = locate(src,lang)
            self.assertFalse(index.issues)
            self.assertEqual(len(list(index.references())),1)
            self.assertFalse(index.unchanged_parameter(node))

    def test_uncertain_patterns_stay_unknown(self):
        for lang,src in [
            ("javascript","function draw(){try {} catch({width}){ pen(width); }}"),
            ("javascript","function draw(){try {} catch(width){var width=1;} pen(width);}"),
            ("cpp","void draw(){try {} catch(int *width){ pen(width); }}")]:
            index,_ = locate(src,lang)
            self.assertTrue(index.issues)
