"""Optional Node comparison for fixed short strings, independent of the schema corpus."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import subprocess

from jstring.shape_patterns import compile_search
from .replay import _check, _json
from .scaling import digest

REFERENCE = r"""
const [patterns, strings] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const results = patterns.map(p => {
  const expression = new RegExp(p, 'u');
  return strings.map(s => expression.test(s) ? '1' : '0').join('');
});
process.stdout.write(JSON.stringify({rows: results, version: process.version}));
"""


def cases():
    alphabet = ("a","b","9"," ","\r","\n","\u2028","🎨")
    values = ["".join(row) for n in range(4) for row in product(alphabet,repeat=n)]
    values += ["\u2029","\v","\f","\t","\ufeff","\u0085","９","é","-","_","aXa","a"*9]
    atoms = ("a","ab","[a-b]","[^9]","(a|9)",".",r"\s",r"\D",r"\w","🎨",r"\n","(a?b)")
    bounds = ("","?","+","*","{0}","{1,2}","{2,}")
    patterns = [before+atom+bound+after for atom,bound in product(atoms,bounds)
                for before,after in (("",""),("^",""),("","$"),("^","$"))]
    patterns += ["","^","$","^$","$^","^a|b$","(a$|^b)","($|a)b","a($|b)","(^a)*",
                 "($a)?b","(a?)*b","^(.?){2}$","a(^b)?","(a|ab){1,2}$","[^-]","[a-]"]
    _check(len(set(patterns))==len(patterns) and len(set(values))==len(values),"duplicate reference case")
    return patterns,values


def compare():
    patterns,values = cases()
    payload = _json([patterns,values])
    response = subprocess.run(["node","-e",REFERENCE],input=payload,capture_output=True,
                              check=True,timeout=15)
    expected = json.loads(response.stdout)
    changes = []
    for i,(pattern,row) in enumerate(zip(patterns,expected["rows"],strict=True)):
        match,_ = compile_search(pattern)
        for j,(value,bit) in enumerate(zip(values,row,strict=True)):
            _check(bit in "01","invalid reference answer")
            if match(value)!=(bit=="1"):
                changes.append([i,j])
    return dict(version=expected["version"],script=digest(Path(__file__)),
                inputs=sha256(payload).hexdigest(),expected=sha256(_json(expected["rows"])).hexdigest(),
                patterns=len(patterns),values=len(values),pairs=len(patterns)*len(values),
                differences=len(changes),first=changes[:8])


if __name__=="__main__":
    result = compare()
    print(json.dumps(result,sort_keys=True))
    raise SystemExit(bool(result["differences"]))
