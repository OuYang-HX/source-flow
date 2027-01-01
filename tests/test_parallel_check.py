"""Small in-memory suites for the module partitioner and group runner."""

import unittest

from evaluation import parallel_check as p


class ParallelCheck(unittest.TestCase):
    def test_partition_keeps_module_order_and_every_case(self):
        class Stroke(unittest.TestCase):
            def test_line(self):
                pass

            def test_arc(self):
                pass

        modules = [type("Brush", (Stroke,), {"__module__": f"palette_{i}"}) for i in range(3)]
        lines = [cls("test_line") for cls in modules]
        arcs = [type("Pen", (Stroke,), {"__module__": cls.__module__})("test_arc")
                for cls in reversed(modules)]
        for jobs in range(1, 5):
            suite = unittest.TestSuite([unittest.TestSuite(lines), unittest.TestSuite(arcs)])
            groups = p.partition(suite, jobs)
            self.assertIsInstance(groups, tuple)
            self.assertTrue(1 <= len(groups) <= jobs)
            for group in groups:
                self.assertIsInstance(group, tuple)
                self.assertTrue(group)
            self.assertCountEqual([id(c) for g in groups for c in g], list(map(id, lines + arcs)))
            for cls in modules:
                parts = [[c for c in g if c.__module__ == cls.__module__] for g in groups]
                self.assertEqual([part for part in parts if part],
                                 [[c for c in lines + arcs if c.__module__ == cls.__module__]])

    def test_partition_rejects_invalid_requests(self):
        class Ink(unittest.TestCase):
            def runTest(self):
                pass

        for jobs in (0, -1, 5, True, False, 2.0, "2", None):
            with self.subTest(jobs=jobs), self.assertRaises(ValueError):
                p.partition(unittest.TestSuite([Ink()]), jobs)
        for cases in ([], [Ink(), Ink()]):
            with self.assertRaises(ValueError):
                p.partition(unittest.TestSuite(cases), 2)

    def test_success_skip_and_expected_failure(self):
        class Page(unittest.TestCase):
            def test_plain(self):
                pass

            @unittest.skip("wet paint")
            def test_wet(self):
                pass

            @unittest.expectedFailure
            def test_faded(self):
                self.fail("faded ink")

        cases = tuple(Page(name) for name in ("test_wet", "test_plain", "test_faded"))
        result = p.run_group(cases)
        self.assertIs(result["ok"], True)
        self.assertEqual(result["ids"], [case.id() for case in cases])
        self.assertEqual(result["run"], 3)
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["expectedFailures"], 1)
        self.assertEqual(result["log"], "")

    def test_subtest_failure_error_and_unexpected_success(self):
        class Panel(unittest.TestCase):
            def test_swatch(self):
                with self.subTest(tone="red"):
                    self.fail("missing pigment")
                with self.subTest(tone="blue"):
                    pass

            def test_fold(self):
                raise ValueError("missing crease")

            @unittest.expectedFailure
            def test_dry(self):
                pass

        cases = tuple(Panel(name) for name in ("test_swatch", "test_fold", "test_dry"))
        result = p.run_group(cases)
        self.assertIs(result["ok"], False)
        self.assertEqual(result["run"], 3)
        self.assertEqual(result["ids"], [case.id() for case in cases])
        for field in ("failures", "errors", "unexpectedSuccesses"):
            self.assertEqual(result[field], 1)
        self.assertIn("missing pigment", result["log"])
        self.assertIn("missing crease", result["log"])

    def test_class_setup_error_does_not_start_a_case(self):
        class Canvas(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise RuntimeError("canvas unavailable")

            def runTest(self):
                pass

        result = p.run_group((Canvas(),))
        self.assertIs(result["ok"], False)
        self.assertEqual(result["errors"], 1)
        self.assertEqual(result["run"], 0)
        self.assertEqual(result["ids"], [])
        self.assertIn("canvas unavailable", result["log"])


    def test_summary_checks_ids_not_only_counts(self):
        class Pencils(unittest.TestCase):
            def runTest(self):
                pass

        cases = (Pencils(),)
        result = p.run_group(cases)
        self.assertTrue(p.summarize((cases,), [result])["ok"])
        self.assertFalse(p.summarize((cases,), [dict(result, ids=["other"])])["ok"])
        self.assertFalse(p.summarize((cases,), [dict(result, errors=1)])["ok"])
        with self.assertRaises(ValueError):
            p.summarize((cases,), [result, result])
