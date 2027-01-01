"""Replay structural column bindings with the same 105 SQLLineage statement ranges."""
from collections import Counter
from pathlib import Path
from time import perf_counter_ns

from . import projection_segments as prev
from .replay import _check, _json
from .scaling import HERE, read, digest

ROOT = HERE/"results"/"postgres_bindings"
OPTIONS = dict(dialect="postgresql",sources="bindings")
BASE = prev.base

# Expected sources use the selected physical column and table token verbatim.
LESSONS = {
    "calibration": [
        ("SELECT cast('2024-06-01' AS date) AS painted", []),
        ("SELECT ok::boolean AS active FROM ink", ["ink.ok"]),
        ("SELECT CAST(height AS numeric(9,3)) AS h FROM tile", ["tile.height"]),
        ('SELECT "Tint" AS hue FROM (SELECT color AS "Tint" FROM ink) AS d', ["ink.color"]),
        ('SELECT d."Tone" AS dark FROM desk d', ['desk."Tone"']),
        ('SELECT value AS "Title" FROM labels', ["labels.value"]),
        ("SELECT hue FROM light LEFT JOIN dark USING (hue)", ["dark.hue","light.hue"]),
        ("SELECT light.hue FROM light JOIN dark USING (hue)", ["light.hue"]),
        ("SELECT width+height AS area FROM a JOIN b USING (width,height)",
         ["a.height","a.width","b.height","b.width"]),
        ("INSERT INTO pad (WITH p AS (SELECT x FROM ink) SELECT x FROM p)", ["ink.x"]),
        ("CREATE TABLE pads AS (WITH src AS (SELECT z FROM paper) SELECT z FROM src)", ["paper.z"]),
        ('SELECT "NotThere" FROM (SELECT x AS other FROM ink) d', None),
        ("SELECT hue FROM a CROSS JOIN b", None),
        ("SELECT * FROM a LEFT JOIN b USING (hue)", None),
        ("SELECT x FROM ink UNION SELECT x,y FROM paper", None),
        ("SELECT CAST(x AS custom_tone) FROM ink", None),
        ("INSERT INTO pad (WITH p AS (SELECT x FROM ink) SELECT x FROM p", None),
    ],
    "heldout": [
        ("SELECT created::date AS day FROM logbook", ["logbook.created"]),
        ("SELECT CAST(flag AS boolean) AS visible FROM paper", ["paper.flag"]),
        ("SELECT start_at::timestamp(2) AS start_time FROM diary", ["diary.start_at"]),
        ('SELECT "tint" FROM (SELECT color AS tint FROM ink) t', ["ink.color"]),
        ('SELECT "A" AS result FROM (SELECT h AS a, s AS "A" FROM swatch) p', ["swatch.s"]),
        ('SELECT "Ink"+"Paper" AS total FROM journal', ['journal."Ink"','journal."Paper"']),
        ("SELECT tone FROM (SELECT x AS tone FROM firsts) l FULL JOIN "
         "(SELECT y AS tone FROM seconds) r USING (tone)", ["firsts.x","seconds.y"]),
        ("SELECT shade FROM paper RIGHT JOIN ink USING (shade)", ["ink.shade","paper.shade"]),
        ("SELECT d.shade FROM paper p JOIN ink d USING (shade)", ["ink.shade"]),
        ("INSERT INTO tile (tone) (WITH p AS (SELECT shade FROM ink) SELECT shade FROM p)", ["ink.shade"]),
        ("CREATE TABLE tile AS (\nWITH p AS (SELECT depth AS h FROM canvas)\nSELECT h FROM p\n)", ["canvas.depth"]),
        ('SELECT "TINT" FROM (SELECT x AS tint FROM ink) t', None),
        ('SELECT v FROM (SELECT x AS v, y AS "v" FROM ink) t', None),
        ("SELECT code FROM a JOIN b USING (code) JOIN c USING (code)", None),
        ("SELECT ink.* FROM ink a", None),
        ("SELECT v FROM a JOIN b USING (k,k)", None),
        ("INSERT INTO tile (WITH p AS (SELECT x FROM ink) SELECT x FROM p) extra", None),
    ],
}


def register():
    return dict(script=digest(Path(__file__)), prior=prev.register(), choices=OPTIONS,
                answers=digest(prev.ROOT/"answers.json"), labels=BASE._hash(LESSONS))


def query(name, data, span, enabled):
    req = BASE.Request(name,*span,prev.FACT,OPTIONS if enabled else None)
    result = BASE.Inspector({name:data}).decide(req)
    status = result.reason.value
    if status!="solved":
        return status,None
    answer = result.answer["facts"][prev.FACT]
    _check(answer["complete"] and not answer["reasons"] and answer["assumptions"]
           and prev._text(data,answer["site"])==data[span[0]:span[1]].decode(),"incorrect source coordinates")
    return status,answer


def classroom():
    counts = {}
    for split,lessons in LESSONS.items():
        group = counts[split] = Counter()
        for src,want in lessons:
            data = src.encode()
            _,answer = query("Sketch.sql",data,(0,len(data)),True)
            if want is None:
                group["guardFailures" if answer else "protected"] += 1
            elif answer is None:
                group["unknown"] += 1
            else:
                actual = sorted(prev._text(data,s["table"])+"."+prev._text(data,s["column"])
                                for p in answer["outputs"] for s in p["sources"])
                group["exact" if actual==want and len(answer["outputs"])==1 else "wrong"] += 1
    return counts


def score(packet):
    previous = read(prev.ROOT/"answers.json")["public"]
    baseline = {k:r["columns"] for k,r in previous.items()}
    delta = prev.prior.compare(dict(prev.prior.seed(),answers=baseline),packet)
    delta["priorChanges"] = sum(p["status"]=="solved" and p!=packet[k] for k,p in baseline.items())
    return delta


def capture(folder,fixtures):
    prev.observations()
    source = prev.prior.seed()
    rows,files = BASE.roster(fixtures)
    _check(source["roster"]==rows,"different upstream input")
    before = read(prev.ROOT/"answers.json")["public"]
    times,packet = Counter(),{}
    lessons = classroom()
    for i,(name,(key,sql,_)) in enumerate(files.items()):
        data = sql.encode()
        span = BASE._pick(source["hits"][name])
        _check(span,"missing original selection")
        for enabled in ((False,True) if i%2 else (True,False)):
            start = perf_counter_ns()
            status,f = query(name,data,span,enabled)
            columns = dict(status=status,actual=BASE.endpoints(data,f) if f else [])
            times["bindings" if enabled else "original"] += perf_counter_ns()-start
            if enabled:
                packet[key] = columns
            else:
                _check(columns==before[key]["columns"],"original behavior changed")
    scores = score(packet)
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"answers.json").write_bytes(_json(packet))
    receipt = dict(engine=BASE.engine_digest(),registration=register(),raw=BASE._hash(packet),
                   timesNs=times,scores=scores,lessons=lessons)
    (folder/"checks.json").write_bytes(_json(receipt))


def observations(folder=ROOT):
    receipt,packet = read(folder/"checks.json"),read(folder/"answers.json")
    _check(register()==receipt["registration"] and BASE._hash(packet)==receipt["raw"],"changed inputs")
    result = score(packet)
    _check(receipt["scores"]==result,"changed grading")
    return result


if __name__=="__main__":
    print(observations())
