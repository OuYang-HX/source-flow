"""A frozen, single-pass protocol for observations of two text rows."""
import argparse
from collections import Counter
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, question_panel as panel
from .replay import _check, _json
from .scaling import HERE, digest, read


def _witness(c, f):
    active = c["matching"]
    grammar = {k: v for k, v in c["options"].items() if k not in ("helpers", "transforms")}
    return (active is not None and f["inputs"] == 2 and f["matching"] == active and not f["excluded"]
            and f["other"] == sorted({0, 1}.difference(active))
            and len(f["parameters"]) == 1 and f["parameters"][0]["changesMatch"] == (len(active) == 1)
            and not f["parameters"][0]["changesReach"] and f["syntax"] == grammar
            and [p["byteOffset"] for p in f["evidence"] if p["role"] == "selected read"] == [
                dict(start=c["argStart"], end=c["argEnd"])])


class TextPanel:
    def __init__(self, script, fixtures, models, counts, options):
        self.script, self.fixtures, self.models = script, fixtures, models
        self.root = HERE / "results" / Path(script).stem.removesuffix("_study")
        self.counts, self.options = counts, options

    def tasks(self):
        cases = self.fixtures.cases()
        rows = {c["id"]: dict(c, options=self.options(c), fact="text_structure") for c in cases}
        _check(len(rows) == len(cases) == len({c["source"] for c in cases}), "repeated inputs")
        _check(self.models.keys() == self.counts.keys()
               and Counter(c["model"] for c in cases) == self.counts, "different denominator")
        return rows

    def register(self, rows):
        value = panel.register(self.script, self.fixtures, rows, self.models)
        value["scripts"]["text_panel.py"] = digest(Path(__file__))
        return value

    def grade(self, packet, rows):
        scores = panel.score(packet, rows, self.models, "text-structure", _witness)
        return scores, _json(list(panel.calls.layer(scores, rows, self.models)))

    def capture(self, folder):
        rows = self.tasks()
        register = self.register(rows)
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "calls.yml").write_bytes(panel.selector(rows))
        packet, times = panel.collect(rows, "text-structure")
        scores, layer = self.grade(packet, rows)
        atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=register, timesNs=times,
                    raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
        (folder / "layer.json").write_bytes(layer)
        for model in self.models:
            print(model, dict(scores[model]["total"]))

    def observations(self, folder=None):
        rows = self.tasks()
        folder = self.root if folder is None else folder
        checks = read(folder / "checks.json")
        _check(self.register(rows) == checks["registration"]
               and (folder / "calls.yml").read_bytes() == panel.selector(rows), "changed registration")
        packet = branch_probe.load(folder / "replies.json.gz", checks["raw"])
        scores, layer = self.grade(packet, rows)
        _check(atlas._hash(scores) == checks["scores"] and (folder / "layer.json").read_bytes() == layer,
               "changed grading")
        return scores

    def main(self):
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--capture", type=Path)
        parser.add_argument("--verify", type=Path, default=self.root)
        args = parser.parse_args()
        if args.capture:
            self.capture(args.capture)
        else:
            print(json.dumps(self.observations(args.verify), sort_keys=True))
