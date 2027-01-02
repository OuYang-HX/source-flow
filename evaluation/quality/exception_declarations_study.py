"""Whole exception declarations in independent drawing exercises."""
from collections import Counter
import json

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, exception_declarations_cards, record_panel, site_panel, site_trial
from .replay import _check, _json
from .scaling import HERE


ROOT = HERE / "results" / "exception_declarations"
MODELS = {"catch": 396, "throws": 397}
RULES = {"catch-java": "catch_clause", "catch-py": "except_clause", "throws-java": "throws"}
CELLS = {("catch", "java"), ("catch", "python"), ("throws", "java")}


def render(model, lang, declaration, parameter=""):
    if lang == "python":
        prefix = f"def paint({parameter}):\n    try:\n        draw()\n    "
        selected = "except" + (" " + declaration if declaration else "") + ":\n        return"
        suffix = "\n"
    elif model == "throws":
        prefix = "class Board {\n    static int paint() "
        selected = "throws " + declaration
        suffix = " { return 2; }\n}\n"
    else:
        prefix = ("class Board {\n    static void draw() {}\n    static void paint() {\n"
                  "        try { draw(); } ")
        selected = "catch (" + declaration + " ex) { return; }"
        suffix = "\n    }\n}\n"
    start = len(prefix.encode())
    return prefix + selected + suffix, start, start + len(selected.encode())


def tasks():
    counts, rows = Counter(), {}
    for (model, lang, split), cards in exception_declarations_cards.cards().items():
        ext = "py" if lang == "python" else "java"
        for name, declaration, general, *parameter in cards:
            label = "unknown" if general is None else "present" if general else "absent"
            counts[model, lang, split, label] += 1
            source, start, end = render(model, lang, declaration, *parameter)
            key = "-".join((model, lang, split, name))
            rows[key] = dict(id=key, file="Board." + ext, language=lang, source=source,
                             start=start, end=end, model=model, split=split,
                             fact="exception_declaration", options=dict(property="general-" + model),
                             expected=label, general=general,
                             group="protection" if general is None else "regular")
    _check(counts == {(model, lang, split, label): n for model, lang in CELLS
                      for split in ("calibration", "heldout")
                      for label, n in (("present", 4), ("absent", 4), ("unknown", 2))},
           "changed exception inventory")
    _check(len(rows) == len({r["source"] for r in rows.values()}) == 60,
           "repeated drawing source")
    return rows


def witness(c, f):
    return (f["site"]["byteOffset"] == dict(start=c["start"], end=c["end"])
            and f["comparison"] == c["expected"] and f["general"] is c["general"]
            and f["property"] == c["options"]["property"])


def population(rows):
    # Two selectors share the Java extension. Bind one role per input file.
    files = {}
    for i, (key, c) in enumerate(rows.items()):
        ext = c["file"].rsplit(".", 1)[1]
        rule = c["model"] + "-" + ext
        _check(rule in RULES, "missing declaration rule")
        files[f"Page{i}.{ext}"] = key, c["source"], [[rule, c["start"], c["end"]]]
    return files


class Trial(site_trial.Trial):
    def score(self, packet):
        rows = self.tasks()
        return site_panel.score(packet, rows, self.models, self.queue, self.witness,
                                population(rows), self.rules)

    def layer(self, scores):
        rows = self.tasks()
        result = []
        for model, cwe in self.models.items():
            rules = {key: kind for key, kind in self.rules.items() if key.startswith(model + "-")}
            for row in site_panel.layer(scores, rows, {model: cwe}, rules, "positions.yml"):
                result.append(dict(row, previous="pair"))
        return _json(result)

    def capture(self, folder):
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "positions.yml").write_bytes(self.selector)
        rows = self.tasks()
        packet, times = record_panel.collect(rows, population(rows), self.rules, self.queue)
        scores = self.score(packet)
        atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=self.register(),
                    timesNs=times, raw=branch_probe.save(folder / "replies.json.gz", packet),
                    scores=atlas._hash(scores)))
        (folder / "layer.json").write_bytes(self.layer(scores))
        print(json.dumps(scores["scan"]["totals"], sort_keys=True))


trial = Trial(script=__file__, dependencies=(exception_declarations_cards,), models=MODELS,
              rules=RULES, prefix="site", queue="exception-declaration", tasks=tasks,
              witness=witness, root=ROOT)
register, capture, observations = trial.register, trial.capture, trial.observations

if __name__ == "__main__":
    trial.main()
