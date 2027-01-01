"""Compare the running engine to a registered Site Trial without re-running its locator."""
from importlib import import_module
import json
from types import SimpleNamespace

from evaluation.cwe.replay import engine_digest
from . import atlas, branch_probe, record_panel, site_panel, site_trial
from .replay import _check
from .scaling import read


def compare(trial):
    """Reuse only verified hits. Recompute all answers, proofs, queue decisions and grading."""
    _check(isinstance(trial,site_trial.Trial),"expected a registered site trial")
    engine = engine_digest()
    def population(rows):
        return site_panel.population(rows,trial.prefix)
    study = SimpleNamespace(observations=trial.observations,tasks=trial.tasks,
                            RULES=trial.rules,ROOT=trial.root,QUEUE=trial.queue)
    rows = trial.tasks()
    packet,times = record_panel.collect(rows,population(rows),trial.rules,trial.queue,
                                        reuse=(study,population))
    checks = read(trial.root/"checks.json")
    prior = branch_probe.load(trial.root/"replies.json.gz",checks["raw"])
    a,b = prior["answers"],packet["answers"]
    _check(a.keys()==b.keys() and prior["hits"]==packet["hits"],"changed selection")
    changed = sorted(k for k in a if atlas._hash(a[k])!=atlas._hash(b[k]))
    packet_hash = atlas._hash(packet)
    grade = atlas._hash(trial.score(packet))
    _check(engine_digest()==engine,"engine changed while rechecking")
    return dict(engine=engine,referenceEngine=checks["engine"],answers=len(a),changed=len(changed),
                firstChanges=changed[:5],raw=packet_hash,scores=grade,timesNs=times,
                identical=packet_hash==checks["raw"] and grade==checks["scores"] and not changed)


if __name__=="__main__":
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("module",help="name of a registered study in evaluation.quality")
    name = parser.parse_args().module
    if not name.isidentifier() or name.startswith("_"):
        parser.error("expected a study module name")
    result = compare(import_module("."+name,__package__).trial)
    print(json.dumps(result,sort_keys=True))
    raise SystemExit(0 if result["identical"] else 1)
