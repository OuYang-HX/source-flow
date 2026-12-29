"""Compare candidate counts and method-level predictions on the same labels."""
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Sample:
    """One labeled method, including methods with no candidate sites."""

    key: str
    cwe: int
    family: str
    variant: str
    label: bool
    raw: int
    kept: int

    def __post_init__(self):
        for name in ("key", "family"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a nonempty string")
        if type(self.cwe) is not int or self.cwe <= 0:
            raise ValueError("cwe must be a positive integer")
        if not (isinstance(self.variant, str) and self.variant.isascii()
                and self.variant.isdigit() and len(self.variant) <= 2):
            raise ValueError("variant must contain one or two digits")
        if type(self.label) is not bool:
            raise ValueError("label must be a boolean")
        if type(self.raw) is not int or type(self.kept) is not int or not 0 <= self.kept <= self.raw:
            raise ValueError("candidate counts must be integers with 0 <= kept <= raw")


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _gain(before: float | None, after: float | None) -> float | None:
    return None if before is None or after is None else after - before


def _matrix(samples: list[Sample], positives: int, count: Callable[[Sample], int]) -> dict:
    sites = tp = fp = 0
    for sample in samples:
        n = count(sample)
        sites += n
        if n:
            if sample.label:
                tp += 1
            else:
                fp += 1
    fn = positives - tp
    negatives = len(samples) - positives
    return {
        "sites": sites, "reviews": tp + fp,
        "tp": tp, "fp": fp, "tn": negatives - fp, "fn": fn,
        "precision": _ratio(tp, tp + fp),
        "recall": _ratio(tp, positives),
        "f1": _ratio(2 * tp, 2 * tp + fp + fn),
        "fpr": _ratio(fp, negatives),
    }


def _summary(samples: list[Sample]) -> dict:
    positives = sum(s.label for s in samples)
    baseline = _matrix(samples, positives, lambda s: s.raw)
    combined = _matrix(samples, positives, lambda s: s.kept)
    sites = baseline["sites"] - combined["sites"]
    reviews = baseline["reviews"] - combined["reviews"]
    fp = baseline["fp"] - combined["fp"]
    return {
        "methods": len(samples), "positives": positives, "negatives": len(samples) - positives,
        "baseline": baseline,
        "combined": combined,
        "delta": {
            "sitesRemoved": sites, "siteReduction": _ratio(sites, baseline["sites"]),
            "reviewsRemoved": reviews, "reviewReduction": _ratio(reviews, baseline["reviews"]),
            "falsePositivesRemoved": fp, "falsePositiveReduction": _ratio(fp, baseline["fp"]),
            "lostPositives": baseline["tp"] - combined["tp"],
            "precisionGain": _gain(baseline["precision"], combined["precision"]),
            "recallGain": _gain(baseline["recall"], combined["recall"]),
        },
    }


def score(samples: Iterable[Sample]) -> dict:
    """Score each method once per view. Undefined ratios and gains are None."""
    rows = list(samples)
    seen = set()
    for row in rows:
        if row.key in seen:
            raise ValueError(f"duplicate sample key: {row.key!r}")
        seen.add(row.key)

    def grouped(key: Callable[[Sample], str]) -> dict:
        buckets = defaultdict(list)
        for row in rows:
            buckets[key(row)].append(row)
        return {k: _summary(buckets[k]) for k in sorted(buckets)}

    return {
        "overall": _summary(rows),
        "byCwe": grouped(lambda s: str(s.cwe)),
        "byFamily": grouped(lambda s: f"{s.cwe}/{s.family}"),
        "byVariant": grouped(lambda s: s.variant.zfill(2)),
    }
