"""Compare only full-string assertions in the external Fowler TOML translation."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
import tomllib

from evaluation.cwe.replay import engine_digest
from .replay import _check, _json
from .scaling import HERE, digest, read

ROOT = HERE / "results" / "fowler_words"
REVISION = "fde4946d4a3cb367338a21493ec91ec7106a12b4"
FILES = {
    "basic.toml":"a82c7e233451cd7cfe0c3d817f3a1ab44478bb81ae62432efdd515fa8370275e",
    "nullsubexpr.toml":"cd812e7e8fa0469253b34f0db93b5883c9d8b9740fc4f7825a38e7df880a4eed",
    "repetition.toml":"8c09164f064b3db81309c53483863bdcec493781644de162416e9f485e772615",
}


def register():
    return dict(suite=REVISION, files=FILES, script=digest(Path(__file__)))


def cases(source):
    for name, expected in FILES.items():
        path = source/name
        _check(digest(path)==expected, "different Fowler translation")
        for i, c in enumerate(tomllib.loads(path.read_text(encoding="utf-8"))["test"]):
            pattern, word, spans = c["regex"], c["haystack"], c["matches"]
            _check(c["match-limit"]==1 and len(spans)<=1, "unknown match format")
            fingerprint = sha256(pattern.encode()).digest()
            split = "heldout" if fingerprint[0]%4==0 else "calibration"
            if c.get("unescape") or c.get("case-insensitive"):
                label = "options"
            elif not spans:
                label = "no"
            elif spans[0][0] == [0,len(word.encode())]:
                label = "yes"
            else:
                # A partial, first match cannot disprove full-language membership.
                label = "partial"
            yield name, i, split, label, pattern, word


def score(rows):
    groups = {k:Counter() for k in ("total","calibration","heldout")}
    _check(len(rows)==len({(r[0],r[1]) for r in rows})==345, "changed denominator")
    for name,index,split,label,result in rows:
        _check(name in FILES and type(index) is int and split in ("calibration","heldout"), "invalid group")
        for counts in (groups[split],groups["total"]):
            counts["total"] += 1
            if label in ("partial","options"):
                _check(result=="excluded","included an ineligible case")
                counts[label] += 1
            else:
                _check(label in ("yes","no") and result in ("yes","no","unknown"), "bad decision")
                counts["eligible"] += 1
                counts["positive" if label=="yes" else "negative"] += 1
                if result=="unknown":
                    counts["unknown_"+label] += 1
                else:
                    counts[{"yes":"tp","no":"tn"}[label] if label==result else
                           ("fp" if result=="yes" else "fn")] += 1
    return groups


def capture(source, dest):
    from jstring.regular_words import compile_word

    roster = list(cases(source))
    start = perf_counter_ns()
    rows = []
    for name,i,split,label,pattern,word in roster:
        answer = "excluded"
        if label in ("yes","no"):
            try:
                check = compile_word(pattern)
            except ValueError:
                answer = "unknown"
            else:
                answer = "yes" if check(word) else "no"
        rows.append([name,i,split,label,answer])
    elapsed = perf_counter_ns()-start
    counts = score(rows)
    dest.mkdir(parents=True, exist_ok=False)
    (dest/"answers.json").write_bytes(_json(rows))
    (dest/"checks.json").write_bytes(_json(dict(engine=engine_digest(),registration=register(),
        timesNs=dict(evaluate=elapsed),scores=counts,receipt=digest(dest/"answers.json"))))


def observations(folder=ROOT):
    checks = read(folder/"checks.json")
    _check(checks["registration"]==register() and checks["receipt"]==digest(folder/"answers.json"),
           "changed public inputs or answers")
    scores = score(read(folder/"answers.json"))
    _check(checks["scores"]==scores,"changed scores")
    return scores


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixtures",type=Path)
    p.add_argument("--capture",type=Path)
    args = p.parse_args()
    if args.capture:
        capture(args.fixtures,args.capture)
    print(observations(args.capture or ROOT))
