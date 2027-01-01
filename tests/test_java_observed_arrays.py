"""Reference identity in one-dimensional classroom drawing trays."""

from unittest import TestCase

from tests.test_java_observed_pairs import decision


class JavaObservedArrays(TestCase):
    def check(self, body, relation, **kwargs):
        fact = decision(body, **kwargs).answer["facts"]["object_paths"]
        self.assertEqual(fact["relation"], relation, fact.get("reasons"))

    def test_computed_size_and_last_slot(self):
        self.check("""
            int n = 2;
            Object[] tray = new Object[n];
            Object x = new Object();
            tray[n - 1] = x;
            Object y = tray[tray.length - 1];
            show(x,y);
        """, "must")

    def test_explicit_and_short_initializers(self):
        for initializer in ("new Object[]{ink, ink}", "{ink, ink}"):
            with self.subTest(initializer=initializer):
                self.check(f"""
                    Object ink = new Object();
                    Object[] dots = {initializer};
                    Object x = dots[0];
                    Object y = dots[1];
                    show(x,y);
                """, "must")

    def test_alias_updates_the_shared_slot_not_the_saved_reference(self):
        self.check("""
            Object[] tray = {new Object()};
            Object[] copy = tray;
            Object x = tray[0];
            if (dark) { copy[0] = new Object(); }
            Object y = tray[0];
            show(x,y);
        """, "may", params="boolean dark")

    def test_fresh_trays_at_one_allocation_site(self):
        self.check("""
            Object[] first = new Object[1];
            Object[] last = first;
            for (int i = 0; i < 2; i++) {
                last = new Object[1];
                if (i == 0) { first = last; }
            }
            first[0] = new Object();
            last[0] = new Object();
            Object x = first[0];
            Object y = last[0];
            show(x,y);
        """, "distinct")

    def test_left_index_is_evaluated_once_before_right_side(self):
        # Save index zero, advance to one, then copy the second dot to zero.
        self.check("""
            Object[] dots = {new Object(), new Object(), new Object()};
            int i = 0;
            dots[i++] = dots[i];
            Object x = dots[0];
            Object y = dots[1];
            show(x,y);
        """, "must")

    def test_concrete_component_and_prefix_increment(self):
        self.check("""
            Sketch[] tiles = new Sketch[2];
            int i = 0;
            Sketch x = new Sketch();
            tiles[++i] = x;
            Sketch y = tiles[1];
            show(x,y);
        """, "must")

    def test_missing_and_unconfirmed_elements(self):
        self.check("Object[] tray = new Object[1]; Object x = tray[0]; Object y = x; show(x,y);",
                   "unknown")
        for index in ("1", "-1", "missingIndex()"):
            with self.subTest(index=index):
                self.check(f"""
                    Object[] tray = new Object[1];
                    Object x = new Object();
                    tray[0] = x;
                    Object y = tray[{index}];
                    show(x,y);
                """, "unknown")

    def test_incompatible_store_and_primitive_arrays(self):
        self.check("""
            Object[] tray = new Sketch[1];
            Object x = new Object();
            tray[0] = x;
            Object y = tray[0];
            show(x,y);
        """, "unknown")
        self.check("""
            int[] levels = {1, 1};
            int x = levels[0];
            int y = levels[1];
            show(x,y);
        """, "unknown")
