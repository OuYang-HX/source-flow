"""Two additional text domains, sharing the same scoring and single-read protocol."""
from collections import Counter

from . import folio_probe as base, paired_questions as paired
from .replay import _check

HASHES = {
    "generator": "f5b8c683883bc40dac129da6ad3bd16badeefb5112c553111e06e4586c0995c5",
    "registration": "110a5b9cddcaf63728d04d313caaba2033ce04754be817680a0eed90025d59a1",
    "cases": "415d460b2bda61b96e246953893a9646e7246bcd1daf9a2c4d107465c4102f32",
    "size": 60
}
TIMER = base.TIMER
legacy = base.legacy


def boards():
    rows = paired.registered("sheets", HASHES)
    _check(len({r["family"] for r in rows}) == len(rows) and
           Counter((r["language"], r["model"], r["split"], r["group"], r["expected"]) for r in rows) ==
           {(lang, model, phase, group, tag): n
            for lang, model in (("java", "holder"), ("go", "go-text")) for phase in paired.SPLITS
            for group, tags, n in (("regular", ("fixed", "varies"), 6),
                                   ("protection", ("unknown",), 3)) for tag in tags}, "unexpected domain")
    return base._validate(rows)


def capture(binary, *, baseline=False):
    return base._capture(boards(), binary, baseline)


def score(packet):
    return base._score(boards(), packet)


def workload(packet):
    return base._workload(boards(), packet)
