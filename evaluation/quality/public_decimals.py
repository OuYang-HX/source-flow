"""Pinned public decimal spellings, used as inert text only."""
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from math import isfinite
from pathlib import Path
import re
from time import perf_counter_ns

from . import atlas
from .replay import _check, _json
from .scaling import digest

URL = "https://raw.githubusercontent.com/python/cpython/v3.12.8/Lib/test/floating_points.txt"
SHA = "9f6ff59deff9a407d6d7f7f41759eef338bb6ebb5d3abae9180efe6c9589b34f"
OPTIONS = dict(model="binary-error",format="binary64",index=0,tolerance="0")


def rows(path):
    raw = Path(path).read_bytes()
    _check(sha256(raw).hexdigest()==SHA,"different public decimal file")
    data = [s.strip() for s in raw.decode("ascii").splitlines() if s.strip() and not s.strip().startswith("#")]
    _check(len(data)==1016 and len(set(data))==1013,"different public denominator")
    for value in data:
        _check(re.fullmatch(r"[+-]?[0-9]+(?:[.][0-9]+)?(?:[Ee][+-]?[0-9]+)?",value),"nondecimal line")
        parsed = float(value)
        _check(isfinite(parsed),"non-finite reference")
        literal = Fraction(Decimal(value))
        stored = Fraction.from_float(parsed)
        source = f"def sheet():\n    spacing = {value}\n    show(spacing)\n"
        a = source.index("show(")
        yield source,a,a+len("show(spacing)"),literal,stored


def reference(path):
    data = list(rows(path))
    return dict(source=SHA,script=digest(Path(__file__)),policy=OPTIONS,
                sources=atlas._hash([s[:3] for s in data]),
                labels=atlas._hash([s[-1].as_integer_ratio() for s in data]),
                inputs=len(data),distinct=1013,exact=sum(v==r for _,_,_,v,r in data))


def capture(path):
    from jstring import Inspector,Request
    from jstring.binary_value import rounded
    from evaluation.cwe.replay import engine_digest
    data = list(rows(path))
    counts,answers = Counter(),[]
    start = perf_counter_ns()
    for src,a,b,literal,ref in data:
        actual = rounded(literal,64)
        counts["valueCorrect" if actual==ref else "valueWrong"] += 1
        choice = Inspector({"Sheet.py":src}).decide(Request("Sheet.py",a,b,"argument_policy",OPTIONS))
        if choice.reason.value!="solved":
            counts["unknown"] += 1
        else:
            f = choice.answer["facts"]["argument_policy"]
            direction = int(ref>literal)-int(ref<literal)
            ok = f["comparison"]==("present" if direction else "absent") and f["direction"]==direction
            counts["policyCorrect" if ok else "policyWrong"] += 1
        answers.append((actual.as_integer_ratio(),atlas._hash(choice.to_dict())))
    elapsed = perf_counter_ns()-start
    return dict(engine=engine_digest(),registration=reference(path),outcomes=atlas._hash(answers),
                counts=dict(counts),timeNs=elapsed)


if __name__=="__main__":
    from argparse import ArgumentParser
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("data",type=Path)
    print(_json(capture(parser.parse_args().data)).decode())
