"""Check sparse and dense pairing against a simple scan of both snapshots."""
import random
import unittest

from jstring.review import _Site, _pair


def reference(old, new, projected):
    pairs = {}
    used = set()
    for site, p in zip(new, projected, strict=True):
        if p is None:
            continue
        hits = [s for s in old if s.location() == p.location()]
        if len(hits) == 1 and sum(q.location() == p.location() for q in projected if q) == 1:
            pairs[site] = hits[0], "mapped"
            used.add(hits[0])
    for site in new:
        if site in pairs or not (site.names or (site.rule, site.label) == ("file", "UNIT")):
            continue

        def matches(s):
            return s.key() == site.key() and s.names == site.names

        hits = list(filter(matches, old))
        if (len(hits) == 1 and sum(map(matches, new)) == 1
                and hits[0] not in used and hits[0].language == site.language):
            pairs[site] = hits[0], "scope"
            used.add(hits[0])
    for site in new:
        if site in pairs:
            prior, method = pairs[site]
            yield prior, site, method
        else:
            shared = any(s not in used and s.key() == site.key() for s in old)
            yield None, site, "unpaired" if shared else "added"
    for site in old:
        if site not in used:
            shared = any(s not in pairs and s.key() == site.key() for s in new)
            yield site, None, "unpaired" if shared else "removed"


class PairScopeCost(unittest.TestCase):
    def test_pair_order_and_ambiguity(self):
        rng = random.Random(560)
        for trial in range(240):
            def site(i):
                span = (i, i + 1)
                return _Site("lesson.py", rng.choice(["file", "function"]), "UNIT",
                             span, span, names=rng.choice([(), ("a",), ("b",), (str(i),)]),
                             language=rng.choice(["python", None]))

            n = rng.randrange(1, 30)
            old = [site(i) for i in range(n)]
            new = [site(i) for i in range(n)]
            projected = old.copy()
            projected[0] = None
            if trial % 2:
                old.extend(site(rng.randrange(n)) for _ in range(rng.randrange(4)))
                new = [site(i) for i in range(rng.randrange(30))]
                projected = [rng.choice([None, None, *old]) for _ in new]
            args = old, new, projected
            self.assertEqual(list(_pair(*args)), list(reference(*args)), trial)

    def test_empty_and_invalid_projection(self):
        self.assertEqual(list(_pair([], [], [])), [])
        with self.assertRaises(ValueError):
            list(_pair([], [], [None]))

    def test_mapped_duplicates_on_either_side(self):
        def snapshot():
            return [_Site("lesson.py", "function", "UNIT", (i, i+1), (i, i+1),
                          names=(str(i),)) for i in range(10)]

        for side in ("old", "new"):
            old, new = snapshot(), snapshot()
            rows = old if side == "old" else new
            rows[1].names = rows[0].names
            args = old, new, [None, *old[1:]]
            self.assertEqual(list(_pair(*args)), list(reference(*args)))
            self.assertEqual(next(_pair(*args))[2], "unpaired")
