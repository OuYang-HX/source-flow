"""Independent numeric expectations for paper numbers assembled from small channels."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re


_INPUTS = "5a8beac08f331cc0ceaa9d45a6c11e33056e3142ee29b9eafd55f0ed19bd7e55"
_LABELS = "2526c0fd352ef964b7d3f3587d0a67e9c09b59d1096ba30fc8a3234b62e121f6"
_EXT = dict(java="java", c="c", cpp="cpp", rust="rs", go="go", python="py",
            typescript="ts", tsx="tsx", arkts="ets", javascript="js")
_TS = {"typescript", "tsx", "arkts"}
_C = {"c", "cpp"}
_KEYS = ("iris", "moss", "clay", "foam")


def _span(before, item):
    a = len(before.encode())
    return dict(line=1 + before.count("\n"), byteOffset=dict(start=a, end=a + len(item.encode())))


def _source(lang, expr, n, variant):
    header = "# 纸\n" if lang == "python" else "// 纸\n"
    if variant == "large":
        header = "#" + "-" * 16384 + "\n"
    param, ret = {"java": ("long", "long"), "rust": ("u32", "u32"), "go": ("uint32", "uint32"),
                  "c": ("unsigned long", "unsigned long"), "cpp": ("unsigned long", "unsigned long"),
                  "python": ("int", "int")}.get(lang, ("number", "number"))
    if variant == "wrong":
        param = {"java": "byte", "rust": "i8", "go": "int8", "c": "signed char",
                 "cpp": "signed char", "python": "bool"}.get(lang, "boolean")
    elif variant == "char":
        param = "unsigned char"
    elif variant in ("int", "unsigned int"):
        param = ret = variant
    elif variant in ("widen", "widen-early"):
        param = "int"
    elif variant == "small":
        param = "byte" if lang == "go" else "u8"
    elif variant == "narrow":
        param = ret = "uint16" if lang == "go" else "u16"
    if lang == "java":
        header += "final class Leaf { static " + ret + " number("
        end, tail = ") { return ", "; } }\n"
    elif lang in _C:
        header += ret + " number("
        end, tail = ") { return ", "; }\n"
    elif lang == "python":
        header += "def number("
        end, tail = ") -> int:\n    return ", "\n"
    elif lang == "rust":
        header += "fn number("
        end, tail = ") -> " + ret + " { ", " }\n"
    elif lang == "go":
        header += "package sheets\nfunc number("
        end, tail = ") " + ret + " { return ", " }\n"
    else:
        header += "function sheet("
        end, tail = (") { return " if lang == "javascript" else "): number { return "), "; }\n"
    names = []
    for i, key in enumerate(_KEYS[:n]):
        if i:
            header += ", "
        if lang in _C | {"java"}:
            header += param + " "
        names.append(_span(header, key))
        header += key
        if lang == "go":
            header += " " + param
        if lang in _TS | {"rust", "python"}:
            header += ": " + param
    header += end
    return header, header + expr + tail, names


def _basis(n, terms, order, width, signed, sign, widened):
    """Handwritten place values describe the numerical response to each unit coordinate.

    Each term is (written argument index, multiplier, retained digit mask).
    With just one set bit, repeated equal weights contribute once under OR.
    """
    rows = []
    for index in range(n):
        for digit in (1, 2, 4, 8, 16, 32, 64, 128):
            atom = {digit * weight for arg, weight, keep in terms if arg == order[index] and digit & keep}
            raw = sum(atom)
            if sign and order[index] == 0 and digit == 128:
                raw = -128
            if widened and raw >= 2**31:
                raw -= 2**32
            raw %= 2**width
            rows.append(raw - 2**width if signed and raw >= 2**(width - 1) else raw)
    return rows


def _case(lang, key, expr, terms=None, *, n=2, required="little", order=None, variant="", sign=False):
    order = order or tuple(range(n))
    prefix, source, names = _source(lang, expr, n, variant)
    site = _span(prefix, expr)
    contract = dict(channels=[names[i]["byteOffset"] for i in order], required=required)
    q = dict(id=lang + "/" + key, file="Leaf." + _EXT[lang], source=source,
             site=site["byteOffset"], contract=contract)
    if terms is None:
        return q, dict(**site, status="unknown", comparison="unknown", required=None, inputs=None, order=None,
                       result=None, bitSources=[], mayBeNegative=None, witness=None, channels=[], slots=[],
                       emptySlots=[], repeatedChannels=[], missingChannels=[], signCopyBits=[], higherBits=[])
    width = (64 if lang == "python" or lang == "java" and variant != "int" else
             16 if variant in ("narrow", "unsigned int") else 32)
    signed = lang == "java" or lang in _TS and not expr.endswith(">>> 0")
    mode = "minimum" if lang in _C else "bounded" if lang == "python" else "number" if lang in _TS else "fixed"
    values = _basis(n, terms, order, width, signed, sign, variant == "widen")
    masks = [sum(2**i for i, v in enumerate(values) if v % (2**(j + 1)) >= 2**j) for j in range(width)]
    witness = None
    for i, actual in enumerate(values):
        channel, exponent = divmod(i, 8)
        inputs = [0] * n
        inputs[channel] = 2**exponent
        expected = 0
        for octet in inputs if required == "big" else reversed(inputs):
            expected = expected * 256 + octet
        if actual != expected:
            witness = dict(inputs=inputs, expected=expected, actual=actual)
            break
    slots, all_weights = [], [[] for _ in range(n)]
    for place in range(n):
        work = [v % 256**(place + 1) // 256**place for v in values]
        channels = [i for i in range(n) if any(work[i * 8:(i + 1) * 8])]
        whole = (len(channels) == 1 and work[8 * channels[0]:8 * channels[0] + 8] ==
                 [1, 2, 4, 8, 16, 32, 64, 128])
        channel = channels[0] if whole else None
        if whole:
            all_weights[channel].append(256**place)
        slots.append(dict(index=place, weight=256**place, channels=channels, channel=channel,
                          kind="whole" if whole else "mixed" if channels else "empty"))
    layout = [s["channel"] for s in slots]
    natural = list(range(n))
    kind = ("little" if layout == natural else "big" if layout == natural[::-1] else
            "permuted" if set(layout) == set(natural) else "irregular")
    evidence = []
    for i, source_arg in enumerate(order):
        pattern = r"\b" + _KEYS[source_arg] + r"\b"
        reads = [_span(prefix + expr[:m.start()], m.group()) for m in re.finditer(pattern, expr)]
        evidence.append(dict(index=i, declaration=names[source_arg], reads=reads, weights=all_weights[i]))
    copied = range(8, width) if sign else range(32, width) if variant == "widen" else ()
    return q, dict(**site, status="exact", comparison="different" if witness else "equivalent",
                   order=kind, required=required, inputs=256**n, result=dict(bits=width, signed=signed, widthKind=mode),
                   bitSources=masks, mayBeNegative=any(v < 0 for v in values), witness=witness,
                   channels=evidence, slots=slots, emptySlots=[s["index"] for s in slots if not s["channels"]],
                   repeatedChannels=[i for i, w in enumerate(all_weights) if len(w) > 1],
                   missingChannels=[i for i in range(n) if not any(values[8 * i:8 * i + 8])],
                   signCopyBits=list(copied), higherBits=[i for i in range(8 * n, width) if masks[i]])


def _layout(*args):
    return [(a, 256**i, 255) for i, a in enumerate(args)]


def _cases(lang):
    def add(*args, **kwargs):
        return _case(lang, *args, **kwargs)

    little = "iris | (moss << 8)"
    big = "(iris << 8) | moss"
    if lang == "javascript":
        yield add("untyped-inputs", little)
        return
    yield add("forward", little, _layout(0, 1))
    yield add("opposite", little, _layout(0, 1), required="big")
    yield add("relabel", little, _layout(0, 1), required="big", order=(1, 0))
    yield add("backward", big, _layout(1, 0), required="big")
    yield add("spelling", "(moss << 8) | iris", _layout(0, 1))
    yield add("plus", "iris + (moss << 8)", _layout(0, 1))
    yield add("scale", "iris + moss * 256", _layout(0, 1))
    yield add("reused", "iris | (iris << 8)", _layout(0, 0))
    yield add("single", "iris << 8", [(0, 256, 255)])
    yield add("merge", "iris | moss", [(0, 1, 255), (1, 1, 255)])
    yield add("off-grid", "iris | (moss << 4)", [(0, 1, 255), (1, 16, 255)])
    yield add("cut", "(iris & 127) | (moss << 8)", [(0, 1, 127), (1, 256, 255)])
    yield add("empty", "iris | (moss << 16)", [(0, 1, 255), (1, 65536, 255)])
    yield add("read-again", "iris | iris | (moss << 8)", _layout(0, 1))
    forward = "iris | (moss << 8) | (clay << 16) | (foam << 24)"
    reverse = "(iris << 24) | (moss << 16) | (clay << 8) | foam"
    permute = "iris | (clay << 8) | (foam << 16) | (moss << 24)"
    repeated = "clay | (moss << 8) | (foam << 16) | (clay << 24)"

    def unsigned(expr):
        return "(" + expr + ") >>> 0" if lang in _TS else expr

    yield add("four", unsigned(forward), _layout(0, 1, 2, 3), n=4)
    yield add("descending", unsigned(reverse), _layout(3, 2, 1, 0), n=4, required="big")
    yield add("permuted", unsigned(permute), _layout(0, 2, 3, 1), n=4)
    yield add("specified", unsigned(permute), _layout(0, 2, 3, 1), n=4, order=(0, 2, 3, 1))
    yield add("four-repeat", unsigned(repeated), _layout(2, 1, 3, 2), n=4)
    if lang in _TS:
        yield add("signed-output", forward, _layout(0, 1, 2, 3), n=4)
    if lang == "java":
        yield add("signed-output", forward, _layout(0, 1, 2, 3), n=4, variant="int")
        yield add("late-widen", forward, _layout(0, 1, 2, 3), n=4, variant="widen")
        yield add("early-widen", forward.replace("foam", "(long)foam"), _layout(0, 1, 2, 3), n=4,
                  variant="widen-early")
        yield add("copy", "(byte)iris | (moss << 8)", _layout(0, 1), variant="int", sign=True)
        yield add("clean", "((byte)iris & 0xff) | (moss << 8)", _layout(0, 1), variant="int")
    if lang in {"go", "rust"}:
        low = "uint32(int8(iris))" if lang == "go" else "((iris as i8) as u32)"
        yield add("copy", low + " | (moss << 8)", _layout(0, 1), sign=True)
        yield add("clean", "(" + low + " & 255) | (moss << 8)", _layout(0, 1))
        packed = ("uint32(iris) | (uint32(moss) << 8)" if lang == "go" else
                  "(iris as u32) | ((moss as u32) << 8)")
        yield add("small", packed, _layout(0, 1), variant="small")
        yield add("narrow", little, _layout(0, 1), variant="narrow")
        yield add("shift-away", "iris | (moss << 12)", [(0, 1, 255), (1, 4096, 255)], variant="narrow")
    if lang in _C:
        cast = ("(unsigned long)iris | ((unsigned long)moss << 8)" if lang == "c" else
                "static_cast<unsigned long>(iris) | (static_cast<unsigned long>(moss) << 8)")
        yield add("small", cast, _layout(0, 1), variant="char")
        yield add("unsigned-int", little, _layout(0, 1), variant="unsigned int")
        yield add("narrow-int", little, variant="int")
        yield add("width", forward, n=4, variant="unsigned int")
        yield add("promote", little, variant="char")
    yield add("wrong-type", little, variant="wrong")
    yield add("overlap", "iris + moss")
    yield add("variable", "iris << moss")
    yield add("outside", "(iris << 8) | margin")
    yield add("intersection", "iris & moss")
    yield add("exclusive", "iris ^ (moss << 8)")
    yield add("large-count", "iris | (moss << 91)")
    yield add("depth", "(" * 34 + little + ")" * 34)
    if lang == "python":
        yield add("extent", little, variant="large")


def _encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _hash(value):
    return sha256(_encode(value)).hexdigest()


def register():
    pairs = [p for lang in _EXT for p in _cases(lang)]
    queries, labels = [q for q, _ in pairs], {q["id"]: l for q, l in pairs}
    if len({_hash((q["file"], q["source"], q["site"], q["contract"])) for q in queries}) != len(pairs):
        raise ValueError("duplicate query")
    if len(labels) != len(pairs):
        raise ValueError("duplicate key")
    digests = _hash(queries), _hash(labels)
    if digests != (_INPUTS, _LABELS):
        raise ValueError(f"changed registration {digests}")
    exact = [l for l in labels.values() if l["status"] == "exact"]
    inventory = dict(inputs=_INPUTS, labels=_LABELS, cases=len(labels),
                     comparisons=dict(Counter(l["comparison"] for l in labels.values())),
                     orders=dict(Counter(l["order"] for l in exact)),
                     two=sum(len(l["channels"]) == 2 for l in exact),
                     four=sum(len(l["channels"]) == 4 for l in exact),
                     signCopies=sum(bool(l["signCopyBits"]) for l in exact),
                     possibleNegative=sum(l["mayBeNegative"] for l in exact))
    return dict(inventory=inventory, queries=queries, labels=labels)


def _read(view, q, mode):
    file, site, contract = q["file"], q["site"], q["contract"]
    if mode == "old":
        return view.at(file, **site, facts="syntax,representation,extensions,shifts,integer_state,number_formats,number_bits")
    if mode == "public":
        return view.assess(file, **site, fact="byte_order", contract=contract)["facts"]["byte_order"]
    from jstring.byte_order import ByteOrderContract, describe
    from jstring.structure import enclosing

    ev = view.evaluator
    node = ev.exact_node(file, **site)
    slots = tuple(ev.exact_node(file, **pair) for pair in contract["channels"])
    requirement = ByteOrderContract(file, node, slots, contract["required"])
    return describe(view._ensure_flow(), file, node, view._unit(enclosing(node), ev.language_of(file)),
                    contract=requirement)


def _score(row, label, counts):
    guard = label["status"] == "unknown"
    exact = (row.get("kind") == "byte-order" and row.get("complete") is (not guard)
             and bool(row.get("reasons")) == guard and bool(row.get("assumptions")) != guard
             and all(k in row and _encode(row[k]) == _encode(v) for k, v in label.items()))
    if exact:
        counts[label["comparison"] + "Exact"] += 1
    elif guard:
        counts["guardError"] += 1
    elif not row.get("complete"):
        counts["unresolved"] += 1
    elif row.get("comparison") != label["comparison"]:
        counts["directionError"] += 1
    else:
        counts["evidenceError"] += 1
    return exact


def replay(ledger, mode, reverse=False):
    from jstring.inspection import Inspector

    counts, cases = Counter(), {}
    for q in reversed(ledger["queries"]) if reverse else ledger["queries"]:
        view = Inspector({q["file"]: q["source"]})
        row = _read(view, q, mode)
        if mode == "old":
            ok = row.get("byteOffset") == q["site"]
            counts["aligned"] += ok
            counts["channelReport"] += any("bitSources" in a and "order" in a for a in row["facts"].values())
            for k, a in row["facts"].items():
                counts[k + "Complete"] += a.get("complete") is True
        else:
            ok = _score(row, ledger["labels"][q["id"]], counts)
        if _read(view, q, mode) != row:
            ok = False
            counts["repeatChanged"] += 1
        cases[q["id"]] = dict(ok=ok, response=row)
    return dict(inventory=ledger["inventory"], counts=dict(counts), digest=_hash(cases), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "old", "typed", "public"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    ledger = register()
    report = ledger if args.mode == "freeze" else replay(ledger, args.mode, args.reverse)
    raw = _encode(report)
    with args.output.open("xb") as out:
        out.write(raw)
    print(json.dumps({k: v for k, v in report.items() if k in {"inventory", "counts", "digest"}}, sort_keys=True))
    if args.verify and args.verify.read_bytes() != raw:
        raise SystemExit("full response differs")
    if any(not row["ok"] for row in report.get("cases", {}).values()):
        raise SystemExit("review recorded discrepancies")


if __name__ == "__main__":
    main()
