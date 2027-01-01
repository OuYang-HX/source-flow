"""Two backward queries on the very same complete-argument captures."""
from collections import Counter
import json
from pathlib import Path
from time import perf_counter_ns

from evaluation.cwe.replay import engine_digest
from jstring.review_context import context_json
from . import argument_selector, atlas, branch_probe, measure_study, question_panel as panel
from .replay import _check
from .scaling import digest, read

QUEUE = "argument-agreement"
LANGS = dict(java="java", js="javascript", ts="typescript", tsx="tsx", ets="arkts",
             py="python", go="go", c="c", cpp="cpp", rs="rust")


class OriginTrial:
    def __init__(self, driver, cards, count, prior, revised, root):
        self.driver = Path(driver)
        self.cards, self.count, self.root = cards, count, root
        self.modes = {"old":prior, "new":revised}

    def tasks(self):
        rows = {}
        for c in self.cards.cases():
            code, item = c["source"].encode(), c["target"].encode()
            i = code.rindex(item)
            j = i + len(item)
            _check(code[i-5:j+1] == b"draw(" + item + b")" and c["id"] not in rows,
                   "expected one complete target argument and a unique id")
            rows[c["id"]] = dict(c, fact="argument_sources", start=i-5, end=j+1, argStart=i, argEnd=j,
                                 language=LANGS[c["file"].rsplit(".", 1)[1]])
        _check(len(rows) == self.count,"changed inventory")
        return rows


    def register(self):
        r = panel.register(__file__, self.cards, self.tasks(), self.modes)
        r["scripts"][self.driver.name] = digest(self.driver)
        r["scripts"]["argument_selector.py"] = digest(Path(argument_selector.__file__))
        return r


    def capture(self,folder):
        rows = self.tasks()
        selector = panel.selector(rows)
        start = perf_counter_ns()
        hits = argument_selector.locate(rows, selector)
        times = Counter(locate=perf_counter_ns() - start)
        _, reached = panel.account(rows, hits)
        answers = {}
        for i,(key,c) in enumerate(rows.items()):
            if key not in reached:
                continue
            saved = answers[key] = {}
            for mode in (self.modes if i%2 else reversed(self.modes)):
                start = perf_counter_ns()
                p = panel._review(dict(c, options=self.modes[mode]), panel.position(c))
                mid = perf_counter_ns()
                after = context_json(p, queue=QUEUE)
                times[mode+"Page"] += perf_counter_ns() - mid
                times[mode] += mid - start
                saved[mode] = dict(report=p, plain=len(context_json(p)), size=len(after), queue=json.loads(after)["queue"])
        packet = dict(hits=hits, answers=answers)
        scores = self.score(packet)
        folder.mkdir(parents=True, exist_ok=False)
        (folder/"calls.yml").write_bytes(selector)
        atlas._save(folder/"checks.json", dict(registration=self.register(), engine=engine_digest(), timesNs=times,
                    raw=branch_probe.save(folder/"replies.json.gz",packet), scores=atlas._hash(scores)))


    def score(self,packet):
        rows = self.tasks()
        scan, reached = panel.account(rows, packet["hits"])
        _check(packet["answers"].keys()==reached, "missing or extra decisions")

        def grade(k,c):
            guard = c["comparison"] is None
            want = c["agreement"] != "uniform"
            counts = Counter(guards=int(guard), regular=int(not guard), missing=int(k not in reached))
            states = []
            for mode in self.modes:
                state, kept, sent = "missing", False, 0
                if k in reached:
                    f, kept, sizes = panel.check_page(packet["answers"][k][mode], c, QUEUE)
                    sent = sizes["nonemptyBytes"]
                    pair = f.get("comparison"), f.get("agreement",{}).get("comparison")
                    if not f["complete"] or "unknown" in pair:
                        state = "unknown"
                    elif pair == (c["comparison"], c["agreement"]):
                        state = "exact"
                    else:
                        state = "wrong"
                states.append((state, kept))
                counts[mode+"_sent"] += sent
                counts[mode+"_kept"] += int(kept)
                if guard:
                    counts[mode+"_guardFailures"] += int(state != "unknown" or not kept)
                else:
                    counts[mode+"_"+state] += 1
                    counts[mode+"_"+measure_study._matrix(want, kept)] += 1
            counts["lostAnswers"] += int(states[0][0]=="exact" and states[1][0]!="exact")
            counts["lostRequired"] += int(want and states[0][1] and not states[1][1])
            return counts

        return dict(scan=scan, **measure_study._summarize(rows,grade))


    def observations(self,folder=None):
        folder = folder or self.root
        meta = read(folder/"checks.json")
        _check(meta["registration"]==self.register() and (folder/"calls.yml").read_bytes()==panel.selector(self.tasks()),
               "different cards or scoring")
        r = self.score(branch_probe.load(folder/"replies.json.gz", meta["raw"]))
        _check(meta["scores"]==atlas._hash(r), "different grades")
        return r
