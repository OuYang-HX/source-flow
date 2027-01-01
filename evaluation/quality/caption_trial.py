"""Shared two-part study for 10 procedural grammars and SQL CASE rows."""
from collections import Counter
from hashlib import sha256
from pathlib import Path

from evaluation.cwe.replay import engine_digest
from . import (argument_selector, atlas, branch_probe, call_observations as calls, finite_positions,
               framing_cases as portable, measure_study, native_ribbons_fixed_study as fixed,
               native_ribbons_study as native, question_panel, record_panel, site_panel,
               rewrites_study)
from .replay import _check, _json
from .scaling import HERE,digest,read

FACT, QUEUE, SQL = rewrites_study.FACT, rewrites_study.QUEUE, rewrites_study.SQL


class CaptionTrial:
    def __init__(self, driver, name, *fixtures):
        self.driver = Path(driver)
        self.root = HERE/"results"/name
        self.fixtures = fixtures
        self.models, self.policies = {}, {}
        for f in fixtures:
            _check(f.MODELS.keys()==f.POLICIES.keys() and self.models.keys().isdisjoint(f.MODELS),
                   "overlapping caption topics")
            self.models.update(f.MODELS)
            self.policies.update(f.POLICIES)
        _check(len(set(self.models.values()))==len(self.models), "duplicate topic")

    def cards(self):
        for f in self.fixtures:
            yield from f.cases()

    def _labels(self, c, indices):
        if c["actual"] is None:
            return dict(group="protection",expected="unknown")
        relation = self.policies[c["model"]]["relation"]
        actual = [i for i,j in enumerate(indices) if c["actual"][j]]
        expected = [i for i,j in enumerate(indices) if c["expected"][j]]
        a,b = set(actual),set(expected)
        diff = {"excess":a-b, "missing":b-a, "different":a^b}[relation]
        return dict(group="regular", expected="present" if diff else "absent", actualRows=actual,
                    expectedRows=expected, disputed=sorted(diff))


    def tasks(self):
        proc, sql = {}, {}
        counts = Counter()
        for c in self.cards():
            model, split = c["model"], c["split"]
            held = split=="heldout"
            i = counts[model,split]
            counts[model,split] += 1
            opts = self.policies[model]
            a,b = c["night"],c["day"]
            base = dict(fact=FACT, model=model, split=split)
            for lang,ext in {**portable._SUFFIX,**native._SUFFIX}.items():
                mod = native if lang in native._SUFFIX else portable
                family = "external-result" if c["actual"] is None else "local" if i%2 else (
                         "inline" if mod is native else "concat")
                src, arg = mod._render(lang,held,a,b,family)
                lo = src.encode().rindex(b"draw(")
                x = lo+len(b"draw(")
                y = x+len(arg.encode())
                key = f"{split}-{model}-{lang}-{i}"
                proc[key] = dict(base, id=key, language=lang, file="Panel."+ext, source=src, start=lo, end=y+1,
                                 argStart=x, argEnd=y, options=opts, **self._labels(c,(0,1)))
            night,day = ("'"+word.replace("|","").replace("'","''")+"'" for word in (a,b))
            if c["actual"] is None:
                day = f"blend({day})"
            case = (f"CASE WHEN p.lit IS NULL THEN {day} ELSE {night} END" if held else
                    f"CASE WHEN lit THEN {day} ELSE {night} END")
            key = f"{split}-{model}-sql-{i}"
            src = f"SELECT {case} AS title FROM canvas p;"
            sql[key] = dict(base, id=key, language="sql", file="Panel.sql",source=src, start=7,
                            end=7+len(case.encode()),options=dict(opts,nulls="possible"),
                            **self._labels(c,(0,0,1) if held else (0,1,0)))
        rows = {**proc, **sql}
        _check(len(proc)==120*len(self.models) and len(sql)==12*len(self.models)
               and len({c["source"] for c in rows.values()})==len(rows),
               "changed or repeated input")
        _check(Counter((c["model"],c["split"],c["expected"]) for c in sql.values()) ==
               {(m,s,e):n for m in self.models for s in ("calibration","heldout")
                for e,n in (("present",3),("absent",2),("unknown",1))}, "changed reference groups")
        return proc, sql


    def register(self):
        proc, sql = self.tasks()
        scripts = (*self.fixtures, rewrites_study, portable, native, fixed, argument_selector, question_panel, record_panel,
                   site_panel, measure_study, calls, finite_positions)
        paths = [Path(__file__), self.driver, *(Path(m.__file__) for m in scripts)]
        return dict(cases=atlas._hash((proc,sql)), scripts={p.name:digest(p) for p in paths}, models=self.models,
                    calls=sha256(fixed.selector(proc)).hexdigest(),
                    casesRule=sha256(finite_positions.render(SQL)).hexdigest())


    def score(self, packet):
        proc,sql = self.tasks()
        p = question_panel.score(packet["proc"],proc,self.models,QUEUE,rewrites_study.witness)
        q = site_panel.score(packet["sql"],sql,self.models,QUEUE,rewrites_study.witness,site_panel.population(sql,"caption"),SQL)
        result = dict(scan={"totals":Counter({k:p["scan"]["totals"][k]+q["scan"]["totals"][k]
                                      for k in ("inputs","reached","candidates","unlabelled")})})
        for m in self.models:
            result[m] = dict(total=p[m]["total"]+q[m]["total"],cells={**p[m]["cells"],**q[m]["cells"]},
                             splits={s:p[m]["splits"][s]+q[m]["splits"][s] for s in p[m]["splits"]})
        return result


    def layer(self, result):
        proc,sql = self.tasks()
        def selected(rows):
            langs = {c["language"] for c in rows.values()}
            return {m:dict(cells={k:v for k,v in result[m]["cells"].items() if k in langs}) for m in self.models}
        rows = list(calls.layer(selected(proc),proc,self.models))
        rows.extend(site_panel.layer(selected(sql),sql,self.models,SQL,"positions.yml"))
        return _json(rows)


    def capture(self, root):
        proc,sql = self.tasks()
        p,t = argument_selector.collect(proc,QUEUE,fixed.selector(proc))
        q,u = record_panel.collect(sql,site_panel.population(sql,"caption"),SQL,QUEUE)
        packet = dict(proc=p,sql=q)
        scores = self.score(packet)
        root.mkdir(parents=True, exist_ok=False)
        (root/"calls.yml").write_bytes(fixed.selector(proc))
        (root/"positions.yml").write_bytes(finite_positions.render(SQL))
        (root/"layer.json").write_bytes(self.layer(scores))
        atlas._save(root/"checks.json",dict(engine=engine_digest(),registration=self.register(),timesNs=dict(proc=t,sql=u),
                    raw=branch_probe.save(root/"replies.json.gz",packet),scores=atlas._hash(scores)))


    def observations(self, root=None):
        root = root or self.root
        x=read(root/"checks.json")
        _check(x["registration"]==self.register() and fixed.selector(self.tasks()[0])==(root/"calls.yml").read_bytes()
               and finite_positions.render(SQL)==(root/"positions.yml").read_bytes(), "different policy inputs")
        scores = self.score(branch_probe.load(root/"replies.json.gz",x["raw"]))
        _check(x["scores"]==atlas._hash(scores) and self.layer(scores)==(root/"layer.json").read_bytes(),
               "different acceptance comparison")
        return scores
