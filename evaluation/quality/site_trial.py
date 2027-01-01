"""Register, capture and replay a frozen collection of whole-node questions."""
from hashlib import sha256
import json
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, record_panel, site_panel
from .replay import _check, _json
from .scaling import digest, read


class Trial:
    def __init__(self, *, script, dependencies, models, rules, prefix, queue, tasks, witness, root,
                 include=None, extra=None):
        self.scripts = [Path(script), *(Path(m.__file__) for m in (*dependencies, record_panel, site_panel,
                        site_panel.question_panel, site_panel.metric, site_panel.finite_positions))]
        self.models, self.rules, self.prefix = models, rules, prefix
        self.queue, self.tasks, self.witness, self.root = queue, tasks, witness, root
        self.include, self.extra = include, extra
        self.selector = site_panel.finite_positions.render(rules)

    def register(self):
        return dict(scripts={p.name: digest(p) for p in (Path(__file__), *self.scripts)},
                    cases=atlas._hash(self.tasks()), selector=sha256(self.selector).hexdigest(), models=self.models)

    def score(self, packet):
        rows = self.tasks()
        scores = site_panel.score(packet, rows, self.models, self.queue, self.witness,
                                  site_panel.population(rows, self.prefix), self.rules)
        if self.extra:
            scores["additional"] = self.extra(rows, packet)
        return scores

    def layer(self, scores):
        rows = site_panel.layer(scores, self.tasks(), self.models, self.rules, "positions.yml")
        return _json([r for r in rows if self.include is None or self.include(r)])

    def capture(self, folder):
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "positions.yml").write_bytes(self.selector)
        rows = self.tasks()
        packet, times = record_panel.collect(rows, site_panel.population(rows, self.prefix), self.rules, self.queue)
        scores = self.score(packet)
        atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=self.register(), timesNs=times,
                    raw=branch_probe.save(folder / "replies.json.gz", packet), scores=atlas._hash(scores)))
        (folder / "layer.json").write_bytes(self.layer(scores))
        print(json.dumps(scores["scan"]["totals"], sort_keys=True))

    def observations(self, folder=None):
        folder = folder or self.root
        checks = read(folder / "checks.json")
        _check(self.register() == checks["registration"] and (folder / "positions.yml").read_bytes() == self.selector,
               "different contracts or rules")
        packet = branch_probe.load(folder / "replies.json.gz", checks["raw"])
        scores = self.score(packet)
        _check(atlas._hash(scores) == checks["scores"] and (folder / "layer.json").read_bytes() == self.layer(scores),
               "changed grading")
        return scores

    def main(self):
        import argparse
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--capture", type=Path)
        parser.add_argument("--verify", type=Path, default=self.root)
        args = parser.parse_args()
        if args.capture:
            self.capture(args.capture)
        else:
            print(json.dumps(self.observations(args.verify), sort_keys=True))
