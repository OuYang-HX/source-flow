"""Two hand-planned drawing lanes. No parser, analyzer or example execution."""
from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import csv
import json
from pathlib import Path

NAMES = {362: "same-board-mutation-inside-an-exclusive-stroke",
         821: "attempted-palette-handoff-allows-premature-sampling",
         1250: "independent-pigment-copies-differ-at-joint-publication"}
LANG = {"java": "java", "py": "python", "go": "go", "c": "c", "cpp": "cpp", "rs": "rust",
        "js": "javascript", "ts": "typescript", "tsx": "tsx", "ets": "arkts"}
NAMED = {"java", "python", "c", "cpp"}
SELECTORS = {}
for ext in LANG:
    SELECTORS["routine-" + ext] = {"java": "method_declaration", "py": "function_definition",
                                   "c": "function_definition", "cpp": "function_definition",
                                   "rs": "function_item"}.get(ext, "function_declaration")
    SELECTORS["mark-" + ext] = {"java": "method_invocation", "py": "call"}.get(ext, "call_expression")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encoded(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()


def digest(obj):
    return sha256(encoded(obj)).hexdigest()


def scope():
    """Only the original matrix determines which cells can be added."""
    from evaluation.cwe import matrix

    path = Path(matrix.__file__).resolve().parent / "results/catalog/matrix.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return {r["cwe"]: {lang: r[lang] for lang in LANG.values()}
                for r in csv.DictReader(handle) if int(r["cwe"]) in NAMES}


def _plans():
    # Strings stand for externally named atomic steps. Signed numbers
    # denote token actions, zero a private step. Labels are handwritten.
    # Opening and closing are distinct, ordered points of one stroke.
    for tag, owners, left, right, expected in (
        ("two-handoffs", [1, 2], ["start", -1, 2, "end", -2], [1, "write", -1, -2], True),
        ("early-grant", [1], ["start", -1, 0, "end", 0], [1, "write", -1, 0], True),
        ("late-barrier", [2], [0, "start", 1, "end", -1], [0, "write", -1, 0], True),
        ("gap", [1], [0, "start", -1, 1, "end", -1], [1, 0, "write", -1], True),
        ("after-stroke", [1], [0, "start", 0, "end", -1], [1, "write", -1, 0], False),
        ("before-stroke", [2], [1, "start", 0, "end", -1], [0, "write", 0, -1], False),
        ("second-ticket", [0, 1], ["start", 1, 0, -1, "end", -2], [0, 2, "write", -2], False),
        ("other-first", [2, 0], [0, 1, "start", "end", -1], [2, "write", -1, -2], False),
        ("other-board", [1], ["start", -1, 0, "end", 0], [1, "write", -1, 0], None),
        ("no-exclusion", [2], [0, "start", 1, "end", -1], [0, "write", -1, 0], None),
        ("read-only", [1], [0, "start", -1, 1, "end", -1], [1, 0, "write", -1], None),
        ("marginal-orders", [0], [1, "start", 0, "end", -1], [1, "write", -1, 0], None),
        ("reversed-sites", [1], [0, "start", 0, "end", -1], [1, "write", -1, 0], None),
        ("over-limit", [1], ["start", -1, "end"] + [0] * 10, [1, "write", -1, 0], None),
    ):
        pairs = [(left.index(boundary), right.index("write")) for boundary in ("start", "end")]
        policy = dict(kind="window", sameBoard=tag != "other-board", exclusive=tag != "no-exclusion",
                      changesBoard=tag != "read-only")
        yield 362, tag, owners, (left, right), pairs, policy, None, expected

    # One-way producer/consumer publication, with no exclusive interval.
    for tag, owners, left, right, expected in (
        ("signal-before-color", [1], [-1, "publish", 0], [1, "sample", -1], True),
        ("crossed-signals", [1, 0], ["publish", 0, -1], [2, "sample", -2], True),
        ("late-wait", [1], ["publish", -1, 0], ["sample", 1, -1], True),
        ("reverse-grant", [2], [1, "publish", -1], ["sample", -1, 0], True),
        ("signal-after-color", [1], ["publish", -1, 0], [1, "sample", -1], False),
        ("read-after-return", [1], [0, "publish", -1], [1, -1, "sample"], False),
        ("second-signal", [0, 1], ["publish", 0, -2], [0, 2, "sample", -2], False),
        ("different-prefaces", [1], [0, "publish", 0, -1], [0, 1, -1, "sample"], False),
        ("no-attempt", [], [0, "publish", 0], [0, "sample", 0], None),
        ("separate-colors", [1, 0], ["publish", 0, -1], [2, "sample", -2], None),
        ("unspecified-order", [2], [1, "publish", -1], ["sample", -1, 0], None),
        ("stalled", [1, 0], [2, "publish", -2], [1, "sample", -1], None),
        ("duplicate-site", [1], [0, "publish", -1], [1, -1, "sample"], None),
    ):
        policy = dict(kind="handoff", samePalette=tag != "separate-colors", requirePublication=tag != "unspecified-order")
        yield 821, tag, owners, (left, right), [(left.index("publish"), right.index("sample"))], policy, None, expected

    # The invisible local drafts start at one common edition. The marker
    # lists change only their respective mathematical integer shade.
    for tag, a, b, expected in (
        ("unequal-addition", [3, -1], [1, 2], True),
        ("undone-on-one", [5, -5], [2, -1], True),
        ("one-step-behind", [4, 0], [2, 1, 0], True),
        ("different-removal", [-2, -2], [1, -2, -2], True),
        ("permutation", [-1, -2], [-2, -1], False),
        ("same-total", [2, 2], [1, 3], False),
        ("restore", [-4, 4], [-1, -1, 2], False),
        ("different-work", [2, -3], [-2, 0, 1], False),
        ("midway-visible", [3, -1], [1, 2], None),
        ("external-update", [-4, 4], [-1, -1, 2], None),
        ("different-editions", [5, -5], [2, -1], None),
        ("different-origin", [-1, -2], [-2, -1], None),
        ("missing-site", [4, 0], [2, 1, 0], None),
    ):
        policy = dict(kind="copies", sameEdition=tag != "different-editions", privateDrafts=tag != "midway-visible",
                      onlyListedWriters=tag != "external-update", initial=[12, 11 if tag == "different-origin" else 12])
        lanes = ([0] * len(a), [0] * len(b))
        yield 1250, tag, [], lanes, [(len(a)-1, len(b)-1)], policy, [a, b], expected


_INVALID = {"over-limit", "reversed-sites", "duplicate-site", "missing-site"}


def _order(events, pair):
    first, second = (1, pair[0]), (2, pair[1])
    if first not in events or second not in events:
        return "unobserved"
    return "before" if events.index(first) < events.index(second) else "after"


def _paper(actions, initial, pairs):
    """Enumerate every possible lane word independently, before observation.

    At a blocked letter the word is discarded unless no lane can advance.
    Different words can share a maximal blocked prefix. Count each once.
    """
    sizes = tuple(map(len, actions))
    length = sum(sizes)
    require(length <= 12, "paper word budget")
    outcomes, waits = {}, set()
    vertices, arcs = [set() for _ in pairs], [set() for _ in pairs]
    for slots in combinations(range(length), sizes[0]):
        held, pos, events = list(initial), [0, 0], []
        prior = None
        for step in range(length + 1):
            now = [(*pos, _order(events, pair)) for pair in pairs]
            for i, state in enumerate(now):
                vertices[i].add(state)
                if prior:
                    arcs[i].add((prior[i], state))
            prior = now
            ready, blocked = [], []
            for index in range(2):
                if pos[index] == sizes[index]:
                    continue
                token = actions[index][pos[index]]
                if token > 0 and held[token-1] != 0:
                    blocked.append(index + 1)
                else:
                    ready.append(index + 1)
            if not ready:
                outcomes[tuple(events)] = (tuple(pos), tuple(held), tuple(blocked))
                break
            waits.update(blocked)
            lane = 1 if step in slots else 2
            if lane not in ready:
                break
            index = lane - 1
            delta = actions[index][pos[index]]
            if delta:
                k = abs(delta) - 1
                require(held[k] == (lane if delta < 0 else 0), "invalid paper token request")
                held[k] = lane if delta > 0 else 0
            events.append((lane, pos[index]))
            pos[index] += 1

    audits = []
    for i, pair in enumerate(pairs):
        endpoints = sorted({(pos, _order(trace, pair), held, blocked)
                            for trace, (pos, held, blocked) in outcomes.items()})
        states = {"blocked" if r[3] else "finish" for r in endpoints}
        orders = {r[1] for r in endpoints} - {"unobserved"}
        audits.append(dict(status=next(iter(states)) if len(states) == 1 else "mixed",
                           order="both" if len(orders) > 1 else next(iter(orders), "unobserved"),
                           states=len(vertices[i]), transitions=len(arcs[i]), waiting=sorted(waits),
                           endpoints=[dict(progress=list(p), order=o, owners=list(h), blocked=list(b))
                                      for p, o, h, b in endpoints]))
    return tuple(outcomes), audits


@lru_cache(maxsize=1)
def _inventory():
    records = []
    for code, tag, owners, roles, pairs, policy, deltas, expected in _plans():
        actions = [[x if type(x) is int else 0 for x in lane] for lane in roles]
        values = None if deltas is None else [n + sum(changes) for n, changes in
                                              zip(policy["initial"], deltas, strict=True)]
        paths, audits = ([], []) if tag in _INVALID else _paper(actions, owners, pairs)
        violations = []
        for trace in paths:
            if not all(len(actions[i]) == sum(lane == i+1 for lane, _ in trace) for i in range(2)):
                continue
            if code == 362:
                outside = (_order(trace, pairs[0]) == "before" and _order(trace, pairs[1]) == "after")
            elif code == 821:
                outside = _order(trace, pairs[0]) == "after"
            else:
                outside = values[0] != values[1]
            if outside:
                violations.append([lane for lane, _ in trace])
        if expected is not None:
            require(paths and all(a["status"] == "finish" for a in audits), "nonterminating paper comparison")
            require(bool(violations) == expected, "hand classification disagrees with the word enumeration")
        if tag == "marginal-orders":
            require(not violations and [a["order"] for a in audits] == ["both", "both"],
                    "insufficient-order control has changed")
        model = dict(owners=owners, actions=actions, pairs=[list(p) for p in pairs], deltas=deltas, policy=policy)
        truth = dict(cwe=code, family=tag, changed=expected, invalid=tag in _INVALID, values=values, audits=audits,
                     maximal=len(paths), deviating=len(violations) if expected is not None else None,
                     example=violations[0] if violations and expected is not None else None)
        records.append((model, truth))
    return records


def _source(ext, lengths):
    """Each complete call has the same spelling. Only the contract supplies roles."""
    if ext == "py":
        text = "# 画板\ndef dot():\n    pass\n"
        header = "def {}():"
    elif ext == "java":
        text = "// 画板\nclass Panel {\nstatic void dot() {}\n"
        header = "static void {}() {{"
    elif ext in {"c", "cpp"}:
        text = "// 画板\nvoid dot(void) {}\n"
        header = "void {}(void) {{"
    elif ext == "go":
        text = "package drawing\n// 画板\nfunc dot() {}\n"
        header = "func {}() {{"
    elif ext == "rs":
        text = "// 画板\nfn dot() {}\n"
        header = "fn {}() {{"
    else:
        result = "" if ext == "js" else ": void"
        text = "// 画板\nfunction dot()" + result + " {}\n"
        header = "function {}()" + result + " {{"
    anchors, lanes = [], []

    def record(key, start, end):
        anchors.append([key + "-" + ext, start, end])
        return dict(line=1 + text.encode()[:start].count(b"\n"), byteOffset=dict(start=start, end=end))

    for name, size in zip(("west", "east"), lengths, strict=True):
        text += "\n"
        start = len(text.encode())
        text += header.format(name)
        calls = []
        for _ in range(size):
            text += "\n    "
            pos = len(text.encode())
            text += "dot()"
            calls.append(record("mark", pos, len(text.encode())))
            if ext not in {"py", "go"}:
                text += ";"
        if ext != "py":
            text += "\n}"
        lanes.append(dict(routine=record("routine", start, len(text.encode())), calls=calls))
        text += "\n"
    if ext == "java":
        text += "}\n"
    return text, lanes, sorted(anchors)


def _question(ext, model, truth):
    steps, tag = model["actions"], truth["family"]
    text, locations, anchors = _source(ext, tuple(map(len, steps)))
    events, measurements = [], []
    for i, lane in enumerate(locations):
        events.append([dict(**loc["byteOffset"], action=step)
                       for loc, step in zip(lane["calls"], steps[i], strict=True)])
        if model["deltas"] is not None:
            measurements.append(dict(phase="exit", lower=0, upper=32, initial=model["policy"]["initial"][i],
                                     events=[dict(**loc["byteOffset"], delta=d) for loc, d in
                                             zip(lane["calls"], model["deltas"][i], strict=True)]))
    if tag == "over-limit":
        events[0] = events[0][:12]
    elif tag == "reversed-sites":
        events[0][:2] = events[0][1::-1]
    elif tag == "duplicate-site":
        events[1][1] = events[1][0]
    elif tag == "missing-site":
        del events[1][0]

    file = "Panel." + ext
    requests = []
    for a, b in model["pairs"]:
        peer = dict(file=file, **locations[1]["calls"][b]["byteOffset"])
        requests.append(dict(site=locations[0]["calls"][a],
                             contract=dict(initial=model["owners"], lanes=events, peer=peer)))
    q = dict(source=text, file=file, anchors=anchors, locations=locations, requests=requests,
             policy=model["policy"], balances=measurements)
    key = digest(q)
    y = dict(id=key, pairs=model["pairs"], actions=steps, **truth)
    return dict(id=key, **q), y


def freeze():
    questions, labels = [], []
    owners = {}
    for ext in LANG:
        for model, truth in _inventory():
            q, y = _question(ext, model, truth)
            require(owners.setdefault(source_id(q), y["cwe"]) == y["cwe"], "text reused under another condition")
            questions.append(q)
            labels.append(y)
    require(len(questions) == len({q["id"] for q in questions}), "duplicate request")
    return questions, labels


def source_id(q):
    return digest([q["file"], q["source"]])


def population(questions):
    files = {}
    for q in questions:
        key = source_id(q)
        name = "drawing" + key[:20] + "." + q["file"].rsplit(".", 1)[1]
        entry = key, q["source"], q["anchors"]
        require(files.setdefault(name, entry) == entry, "inconsistent syntax inventory")
    return files
