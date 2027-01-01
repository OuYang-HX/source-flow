"""Immutable native text arguments with the independently corrected C selector."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from . import argument_selector, atlas, branch_probe, native_caption_cases as cards
from . import native_ribbons_fixed_study as locator
from .origin_pair import OriginPair
from .replay import _check
from .scaling import HERE, digest, read

OPTIONS = dict(boundary="snapshot", selection="argument", returns="text",
               resolution="direct-names", callerIndex="by-name", agreement="expressions")


class NativePair(OriginPair):
    def register(self):
        result = super().register()
        result["scripts"]["native_ribbons_fixed_study.py"] = digest(Path(locator.__file__))
        result["selector"] = sha256(locator.selector(self.tasks())).hexdigest()
        return result

    def before(self, folder):
        rows = self.tasks()
        start = perf_counter_ns()
        hits = argument_selector.locate(rows, locator.selector(rows))
        times = Counter(locate=perf_counter_ns()-start)
        packet = dict(hits=hits, answers=self._side(hits, "old", times))
        folder.mkdir(parents=True, exist_ok=False)
        atlas._save(folder/"before.json", dict(registration=self.register(), engine=engine_digest(), timesNs=times,
                    raw=branch_probe.save(folder/"prior.json.gz", packet)))

    def after(self, prior, folder):
        meta = read(prior/"before.json")
        _check(meta["registration"] == self.register() and meta["engine"] != engine_digest(),
               "different experiment")
        old = branch_probe.load(prior/"prior.json.gz", meta["raw"])
        times = Counter(meta["timesNs"])
        new = self._side(old["hits"], "new", times)
        _check(new.keys() == old["answers"].keys(), "changed selection")
        packet = dict(hits=old["hits"], answers={k:dict(old=v, new=new[k]) for k,v in old["answers"].items()})
        scores = self.score(packet)
        folder.mkdir(parents=True, exist_ok=False)
        (folder/"calls.yml").write_bytes(locator.selector(self.tasks()))
        atlas._save(folder/"checks.json", dict(registration=meta["registration"], engine=engine_digest(),
                    prior=meta["engine"], priorRaw=meta["raw"], timesNs=times, scores=atlas._hash(scores),
                    raw=branch_probe.save(folder/"replies.json.gz", packet)))

    def observations(self, folder=None):
        folder = folder or self.root
        meta = read(folder/"checks.json")
        _check(meta["registration"] == self.register() and (folder/"calls.yml").read_bytes()
               == locator.selector(self.tasks()), "changed selectors or labels")
        packet = branch_probe.load(folder/"replies.json.gz", meta["raw"])
        earlier = dict(hits=packet["hits"], answers={k:a["old"] for k,a in packet["answers"].items()})
        scores = self.score(packet)
        _check(meta["priorRaw"] == atlas._hash(earlier) and meta["prior"] != meta["engine"]
               and meta["scores"] == atlas._hash(scores), "changed answers")
        return scores


TRIAL = NativePair(__file__, cards, 72, OPTIONS, OPTIONS, HERE/"results"/"native_caption")
observations = TRIAL.observations

if __name__ == "__main__":
    print(observations()["total"])
