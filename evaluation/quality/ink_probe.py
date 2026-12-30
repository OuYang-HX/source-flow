"""Second, separately registered trial. No dependency on the Java runtime."""
from hashlib import sha256
from pathlib import Path

from . import brush_cases, brush_probe as first
from .replay import _check, _json
from .scaling import digest, read

REGISTERED = "108d5713069e326fa8ee4e9efbc6212b215f5658f002f56706875cd79b23c9a4"
GENERATOR = "2c26d51d007810df015159cc1d989ad34b1463835da8e7c4673e84920e2e8983"
FIRST_ANSWERS = "154736389c79230aff9b5b08b5cb8413d9a0a6eb6242fe1d97e60e3a5eb315fc"
FIRST_SCORES = "a7406190b79606bb42120d88b86d811f314555c51469081a5e7c8e18c5b5a7c0"
ROOT = Path(__file__).resolve().parent / "results"


def boards():
    from . import ink_cases
    _check(sha256(Path(ink_cases.__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == GENERATOR,
           "different independent generator")
    result = {}
    for key, module, expected in (("primary", brush_cases, first.REGISTERED), ("ink", ink_cases, REGISTERED)):
        path = ROOT / (module.__name__.rsplit(".", 1)[1]) / "registration.json"
        _check(digest(path) == expected and read(path) == module.registration(), "changed case board")
        result[key] = module.frozen()
    return result


def capture(sets, *, binary, archive):
    first.branch_study.original.rule_docs("java")
    data = {}
    for key in ("primary", "ink", "public"):
        if key == "public":
            sources = first.locator.sources(archive)
        else:
            sources = {row["id"]: row["source"].encode() for row in sets[key]}
            _check(len(sources) == len(sets[key]), "duplicate identifiers")
        anchors = first.locator.locate(binary, "java", sources)
        data[key] = first._answers(sources, anchors, integers=True)
    return data


def score(sets, data, previous):
    _check(set(data) == {"primary", "ink", "public"} and set(sets) == {"primary", "ink"},
           "different cohorts")
    _check(sha256(_json(previous)).hexdigest() == FIRST_ANSWERS and
           sha256(_json(first.score(sets["primary"], previous))).hexdigest() == FIRST_SCORES,
           "different first evaluation")
    for name in ("primary", "public"):
        for field in ("anchors", "before"):
            _check(_json(data[name][field]) == _json(previous[name][field]), "changed baseline")
    return dict(primary=first._primary(sets["primary"], data["primary"]),
                public=first._public(data["public"]),
                ink=first._primary(sets["ink"], data["ink"], inventory=(198, 192)))


def jobs(sets, data, group, *, archive=None):
    _check(group in {"primary", "ink", "public"}, "unknown board")
    return first.jobs(sets.get(group), data, group, archive=archive)
