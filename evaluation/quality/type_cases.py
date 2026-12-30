"""Original one-item drawing policies and paper truth tables. No analyzer imports."""

from __future__ import annotations

from hashlib import sha256
import json

NAMES = {1287: "drawing-guard-admits-unexpected-type-while-preserving-required-type"}
LANG = {"py": "python", "js": "javascript", "ts": "typescript", "tsx": "tsx", "ets": "arkts"}
SELECTORS = {
    "observe-" + ext: "function_definition" if ext == "py" else "function_declaration" for ext in LANG
}
# In 0.29 the complete row for 1287 is open. No repeated cells may be appended.
OPEN = frozenset((1287, lang) for lang in LANG.values())
BASE = "0c1460b3b053bd09be4ba668c12d1ac6e6a3b8fb58b3b1d8d77a4dd5be6df0c7"
_PY = dict(I="int", F="float", S="str", B="bool", Y="bytes", N="NoneType")
_ES = dict(N="number", S="string", B="boolean", T="null", U="undefined")


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()


def digest(obj):
    return sha256(encoded(obj)).hexdigest()


def require(test, message):
    if not test:
        raise ValueError(message)


def _python():
    # Each atom records (source, kind, test labels, negated operator, reached, yes).
    # Last two columns are hand columns within the indicated paper domain.
    d = "IFSBYN"
    pair = ("radius", "rings", d, "I")
    a = ("isinstance(rings, (float, int))", "instance", "float int", False, d, "FIB")
    b = ("type(rings) is not float", "exact-type", "float", True, "FIB", "IB")
    yield *pair, True, "IB", "{} and {}", (a, b)
    c = ("type(rings) is not bool", "exact-type", "bool", True, "IB", "I")
    yield *pair, False, "I", "{} and {} and {}", (a, b, c)

    d = "NYBFIS"
    pair = ("caption", "text", d, "S")
    a = ("None is not text", "none", "NoneType", True, d, "YBFIS")
    b = ("isinstance(text, (bytes, str))", "instance", "bytes str", False, "YBFIS", "YS")
    yield *pair, True, "SY", "{} and {}", (a, b)
    c = ("type(text) is str", "exact-type", "str", False, "YBFIS", "S")
    yield *pair, False, "S", "{} and {}", (a, c)

    d = "BSFNIY"
    pair = ("visible", "mark", d, "B")
    a = ("type(mark) is bool", "exact-type", "bool", False, d, "B")
    b = ("mark is None", "none", "NoneType", False, "SFNIY", "N")
    yield *pair, True, "BN", "{} or {}", (a, b)
    c = ("isinstance(mark, (bool, bytes))", "instance", "bool bytes", False, d, "BY")
    e = ("type(mark) is bytes", "exact-type", "bytes", False, "BY", "Y")
    yield *pair, False, "B", "{} and not {}", (c, e)

    d = "YIBSNF"
    pair = ("tint", "alpha", d, "F")
    a = ("type(alpha) is not float", "exact-type", "float", True, d, "YIBSN")
    b = ("type(alpha) is not int", "exact-type", "int", True, "YIBSN", "YBSN")
    yield *pair, True, "IF", "not ({} and {})", (a, b)
    c = ("isinstance(alpha, (str, float))", "instance", "str float", False, d, "SF")
    e = ("type(alpha) is str", "exact-type", "str", False, "SF", "S")
    yield *pair, False, "F", "{} and not {}", (c, e)


def _ecma():
    d = "USBTN"
    pair = ("radius", "rings", d, "N")
    a = ('typeof rings === "number"', "typeof", "number", False, d, "N")
    b = ("rings === null", "nullish", "null", False, "USBT", "T")
    yield *pair, True, "NT", "{} || {}", (a, b)
    c = ("rings !== null", "nullish", "null", True, d, "USBN")
    e = ('"number" === typeof rings', "typeof", "number", False, "USBN", "N")
    yield *pair, False, "N", "{} && {}", (c, e)

    d = "BTNSU"
    pair = ("caption", "text", d, "S")
    a = ("undefined !== text", "nullish", "undefined", True, d, "BTNS")
    b = ('typeof text !== "number"', "typeof", "number", True, "BTNS", "BTS")
    c = ("null !== text", "nullish", "null", True, "BTS", "BS")
    yield *pair, True, "SB", "{} && {} && {}", (a, b, c)
    e = ('typeof text === "boolean"', "typeof", "boolean", False, "BS", "B")
    yield *pair, False, "S", "{} && {} && {} && !({})", (a, b, c, e)

    d = "NTUBS"
    pair = ("visible", "mark", d, "B")
    a = ('"boolean" === typeof mark', "typeof", "boolean", False, d, "B")
    b = ("mark === undefined", "nullish", "undefined", False, "NTUS", "U")
    yield *pair, True, "BU", "{} || {}", (a, b)
    c = ("mark === null", "nullish", "null", False, d, "T")
    e = ('typeof mark !== "boolean"', "typeof", "boolean", True, "NUBS", "NUS")
    yield *pair, False, "B", "!({} || {})", (c, e)

    d = "STNBU"
    pair = ("tint", "alpha", d, "N")
    a = ('typeof alpha !== "number"', "typeof", "number", True, d, "STBU")
    b = ('typeof alpha !== "string"', "typeof", "string", True, "STBU", "TBU")
    yield *pair, True, "NS", "!({} && {})", (a, b)
    c = ("alpha !== undefined", "nullish", "undefined", True, d, "STNB")
    e = ('typeof alpha === "number"', "typeof", "number", False, "STNB", "N")
    yield *pair, False, "N", "{} && {}", (c, e)


def _site(source, token, start=0):
    raw = source.encode()
    at = raw.index(token.encode(), start)
    return dict(line=1 + raw[:at].count(b"\n"), byteOffset=dict(start=at, end=at + len(token.encode())))


def _bits(domain, subset):
    return "".join("1" if t in subset else "0" for t in domain)


def _frame(ext, name, slot, expr):
    if ext == "py":
        fn = f"def allows_{name}({slot}: object) -> bool:\n    return {expr}"
        source = "# 画板单项\n" + fn + "\n"
    else:
        ann = dict(
            js="", ts=": unknown", tsx=": unknown", ets=": number | string | boolean | null | undefined"
        )[ext]
        out = "" if ext == "js" else ": boolean"
        fn = f"function allows_{name}({slot}{ann}){out} {{\n  return {expr};\n}}"
        source = "// 画板单项\n" + fn + "\n"
    q = dict(
        file="Drawing." + ext,
        source=source,
        site=_site(source, fn),
        fact="type_partitions",
        selector="observe-" + ext,
    )
    return q, _site(source, slot, source.encode().index(b"(")), _site(source, expr)


def _expected(types, domain, required, passed, source, slot, expression, atoms):
    def witness(part):
        return next(([types[t]] for t in domain if t in part), None)

    actual = set(domain) & set(passed)
    wanted = set(required) if required is not None else None
    denied = set(domain) - actual
    acceptance = None
    if wanted is not None:
        excess, lost = actual - wanted, wanted - actual
        acceptance = dict(
            matches=actual == wanted,
            extraCount=len(excess),
            missingCount=len(lost),
            extraWitness=witness(excess),
            missingWitness=witness(lost),
        )
    pos = expression["byteOffset"]["start"]
    probes = []
    for text, kind, tests, negative, reached, yes in atoms:
        require(set(yes) <= set(reached) <= types.keys(), "invalid paper row")
        loc = _site(source, text, pos)
        pos = loc["byteOffset"]["end"]
        probes.append(
            dict(
                kind=kind,
                tests=tests.split(),
                negative=negative,
                axes=[0],
                reachedBits=_bits(domain, reached),
                trueBits=_bits(domain, yes),
                falseBits=_bits(domain, set(reached) - set(yes)),
                **loc,
            )
        )
    return dict(
        status="exact",
        complete=True,
        reasons=[],
        expression=expression,
        verdict="mixed" if actual and denied else "always-true" if actual else "always-false",
        inputs=len(domain),
        counts=dict(true=len(actual), false=len(denied)),
        trueBits=_bits(domain, actual),
        falseBits=_bits(domain, denied),
        trueWitness=witness(actual),
        falseWitness=witness(denied),
        acceptance=acceptance,
        probes=probes,
        parameters=[dict(index=0, declaration=slot, types=[types[t] for t in domain])],
    )


def _rows(ext):
    py = ext == "py"
    types = _PY if py else _ES
    for family, slot, d, wanted, changed, yes, fmt, atoms in (_python() if py else _ecma()):
        require(
            len(d) == len(types)
            and set(d) == types.keys()
            and wanted in yes
            and set(yes) <= set(d)
            and changed is (len(set(yes)) > 1),
            "inconsistent direction",
        )
        expr = fmt.format(*(a[0] for a in atoms))
        q, decl, span = _frame(ext, family, slot, expr)
        requests = [("comparison", d, wanted, changed)]
        if family == "radius" and not changed:
            # The same predicate and source are deliberately re-used under distinct policies.
            requests.extend(
                [
                    ("uncontracted", d, None, None),
                    ("both", d, "S", None),
                    ("missing", d.replace(wanted, ""), "S", None),
                ]
            )
        for role, domain, required, expected in requests:
            spec = dict(axes=[[types[t] for t in domain]])
            if required is not None:
                spec.update(accepted=_bits(domain, required))
            table = _expected(types, domain, required, yes, q["source"], decl, span, atoms)
            yield dict(q, contract=spec), dict(family=family, role=role, changed=expected, expect=table)
        if len(requests) > 1:
            for bad in (dict(axes="string"), dict(axes=[[types[t] for t in d]], accepted=3)):
                yield dict(q, contract=bad), dict(family=family, role="invalid", changed=None, expect=None)

    value = 'isinstance(pen, str) and pen == "fine"' if py else 'typeof pen === "number" && pen === 3'
    deep = ("not " * 26 + "(type(pen) is int)") if py else "!" * 26 + '(typeof pen === "number")'
    axis = list(types.values())
    for role, expr in (("value", value), ("depth", deep)):
        q, _, _ = _frame(ext, "outline", "pen", expr)
        yield dict(q, contract=dict(axes=[axis], accepted="1" + "0" * (len(axis) - 1))), dict(
            family="outline", role=role, changed=None, expect=None
        )


def freeze():
    questions, labels = [], []
    for ext in LANG:
        for q, y in _rows(ext):
            key = digest(q)
            questions.append(dict(q, id=key))
            labels.append(dict(y, id=key, cwe=1287 if y["changed"] is not None else None))
    require(len({q["id"] for q in questions}) == len(questions), "duplicate request")
    return questions, labels


def source_id(q):
    return digest([q["file"], q["source"]])


def population(questions):
    result = {}
    for q in questions:
        key = source_id(q)
        filename = "Drawing" + key[:20] + "." + q["file"].rsplit(".", 1)[1]
        span = q["site"]["byteOffset"]
        entry = (key, q["source"], [[q["selector"], span["start"], span["end"]]])
        require(result.setdefault(filename, entry) == entry, "source identity collision")
    return result
