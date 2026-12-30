"""Secondary Go exercises. Original outcomes and denominators remain frozen."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256

from . import branch_probe, gouache_probe as primary
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "gouache_go"
REGISTERED = "f8c77b898ab89efdae1f187330e5fecaf8dea69e738ac28cd2c2a9ba4317fa5d"
GENERATOR = "9cf4de8852a925dbde5b51faf55d27613718481efe0ca8429c3507dfe26d30a5"


def boards():
    from . import gouache_go_cases
    path = HERE / "results" / "gouache_go_cases" / "registration.json"
    _check(digest(path) == REGISTERED and digest(HERE / "gouache_go_cases.py") == GENERATOR
           and _json(gouache_go_cases.registration()) == _json(read(path)), "changed Go population")
    cases = gouache_go_cases.frozen()
    _check(Counter((c["language"], c["group"]) for c in cases) ==
           {("go", "regular"): 32, ("go", "protection"): 8}
           and len({c["id"] for c in cases}) == 40, "changed Go inventory")
    return cases


def diagnostic():
    """After-the-fact sensitivity check only. Never score these edited fragments."""
    cases = [c for c in primary.boards() if c["language"] == "go"]
    change = "package paint\n"

    def reply(c):
        question = primary._request(c, "after")
        result, = primary.previous._execute(c, [question])
        fact = result["answer"]["facts"][primary.FACT]
        return dict(reason=result["reason"], details=fact["reasons"])

    results = []
    for case in cases:
        adjusted = deepcopy(case)
        adjusted["source"] = change + case["source"]
        for location in [adjusted, *adjusted["contract"]["events"]]:
            for bound in ("start", "end"):
                location[bound] += len(change)
        results.append(dict(id=case["id"], group=case["group"], original=reply(case), edited=reply(adjusted)))
    return results


def capture(binary=None):
    cases = boards()
    # The registered multi-grammar bundle includes ArkTS. Keep the original
    # population for parser configuration and check every old position.
    # Only secondary cases go to the answer recorder and the scorer.
    old = primary.boards()
    _check(not {c["id"] for c in old} & {c["id"] for c in cases}, "overlapping identifiers")
    all_positions = primary._points(old + cases, binary)
    _check({c["id"]: all_positions[c["id"]] for c in old} == primary._points(old),
           "different original locations")
    packet = primary._capture(cases, {c["id"]: all_positions[c["id"]] for c in cases})
    return packet, primary._score(cases, packet), diagnostic()


def save_to(folder, binary):
    packet, results, sensitivity = capture(binary)
    folder.mkdir()
    raw = branch_probe.save(folder / "answers.json.gz", packet)
    (folder / "observations.json").write_bytes(_json(results))
    (folder / "sensitivity.json").write_bytes(_json(sensitivity))
    checks = dict(generator=GENERATOR, registration=REGISTERED, answers=raw,
                  selected=sha256(primary.finite_positions.render(primary.RULES)).hexdigest(),
                  observations=digest(folder / "observations.json"),
                  sensitivity=digest(folder / "sensitivity.json"))
    (folder / "checks.json").write_bytes(_json(checks))
    return checks


def verify(folder=ROOT, *, binary=None):
    checks = read(folder / "checks.json")
    packet = branch_probe.load(folder / "answers.json.gz", checks["answers"])
    _check((checks["generator"], checks["registration"]) == (GENERATOR, REGISTERED)
           and checks["selected"] == sha256(primary.finite_positions.render(primary.RULES)).hexdigest(),
           "changed Go inputs or selectors")
    for name in ("observations", "sensitivity"):
        _check(checks[name] == digest(folder / (name + ".json")), "different Go result")
    result = primary._score(boards(), packet)
    _check(_json(result) == (folder / "observations.json").read_bytes(), "different secondary score")
    if binary is not None:
        actual, report, revised = capture(binary)
        _check(_json(actual) == _json(packet) and _json(report) == _json(result) and
               _json(revised) == (folder / "sensitivity.json").read_bytes(), "inconsistent Go replay")
    return result
