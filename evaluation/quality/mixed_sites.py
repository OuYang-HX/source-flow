"""Frozen whole-site panels whose questions depend on different node kinds."""
import json

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, record_panel, site_panel, site_trial
from .replay import _json


class MixedSites(site_trial.Trial):
    @staticmethod
    def files(rows):
        result = {}
        for i,(key,c) in enumerate(rows.items()):
            ext = c["file"].rsplit(".",1)[-1]
            result[f"Page{i}.{ext}"] = (key,c["source"],[[c["model"]+"-"+ext,c["start"],c["end"]]])
        return result

    def score(self,packet):
        rows = self.tasks()
        return site_panel.score(packet,rows,self.models,self.queue,self.witness,self.files(rows),self.rules)

    def layer(self,scores):
        result = []
        rows = self.tasks()
        for model,cwe in self.models.items():
            selected = {k:v for k,v in self.rules.items() if k.startswith(model+"-")}
            result.extend(site_panel.layer(scores,rows,{model:cwe},selected,"positions.yml"))
        return _json([row for row in result if self.include is None or self.include(row)])

    def capture(self,folder):
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "positions.yml").write_bytes(self.selector)
        rows = self.tasks()
        packet,times = record_panel.collect(rows,self.files(rows),self.rules,self.queue)
        scores = self.score(packet)
        atlas._save(folder / "checks.json", dict(engine=engine_digest(), registration=self.register(), timesNs=times,
                    raw=branch_probe.save(folder / "replies.json.gz",packet), scores=atlas._hash(scores)))
        (folder / "layer.json").write_bytes(self.layer(scores))
        print(json.dumps(scores["scan"]["totals"],sort_keys=True))
