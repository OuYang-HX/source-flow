"""Independent frozen bit-extension facts and separate display-format contracts."""
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from pathlib import Path


FROZEN = "26fbc6520eb7e005a5af1fc50bfab34736eb84cb2c8a25a582f05df5b2cfbc73"
LANGUAGES = ("java", "go", "rs")
MODES = ("zero", "sign")
FIELD_TYPES = dict(fromBits=int, toBits=int, sourceSigned=bool, targetSigned=bool,
                   extension=str, highOnes=str)


@dataclass(frozen=True)
class Integer:
    name: str
    bits: int | None
    signed: bool | None


@dataclass(frozen=True)
class Case:
    key: str
    file: str
    source: str
    span: tuple[int, int]
    form: str
    category: str
    input_type: Integer
    output_type: Integer
    domain: tuple[str, str] | None
    expected: dict | None
    contracts: tuple[dict, ...]


def _types(ext):
    if ext == "java":
        return (Integer("byte", 8, True), Integer("short", 16, True), Integer("char", 16, False),
                Integer("int", 32, True), Integer("long", 64, True))
    widths = (8, 16, 32, 64) if ext == "go" else (8, 16, 32, 64, 128)
    prefixes = ("int", "uint") if ext == "go" else ("i", "u")
    return tuple(Integer(prefix + str(bits), bits, prefix == prefixes[0])
                 for bits in widths for prefix in prefixes)


def _witness(source, target, value, required):
    """Actual bits by modular arithmetic, required bits by prefixing a bit string."""
    low = format(value % 2**source.bits, f"0{source.bits}b")
    fill = low[0] if required == "sign" else "0"
    required_bits = fill * (target.bits - source.bits) + low
    actual_bits = format(value % 2**target.bits, f"0{target.bits}b")
    return dict(value=str(value), actualBits=actual_bits, requiredBits=required_bits)


def _contract(source, target, lower, upper, required):
    # The only domains used here are full integer ranges and singletons. On
    # either domain the high source bit changes at most once, so the two
    # endpoints suffice to demonstrate both regions when both are nonempty.
    same = different = None
    for value in (lower, upper):
        row = _witness(source, target, value, required)
        if row["actualBits"] == row["requiredBits"]:
            same = row
        else:
            different = row
    if required == ("sign" if source.signed else "zero"):
        if different:
            raise ValueError("inconsistent native extension")
        effect = "same-mode"
    elif not different:
        effect = "same-bits"
    else:
        effect = "some-different" if same else "all-different"
    return dict(required=required, effect=effect, equalWitness=same, differentWitness=different)


def _reference(source, target, value):
    if source.bits is None or target.bits is None or target.bits <= source.bits:
        return None, None, ()
    lower = -(2 ** (source.bits - 1)) if source.signed else 0
    upper = lower + 2**source.bits - 1
    if value is not None:
        if not lower <= value <= upper:
            raise ValueError("unrepresentable source value")
        lower = upper = value
    high = "none" if lower >= 0 else "all" if upper < 0 else "some"
    expected = dict(fromBits=source.bits, toBits=target.bits, sourceSigned=source.signed,
                    targetSigned=target.signed, extension="sign" if source.signed else "zero",
                    highOnes=high)
    contracts = tuple(_contract(source, target, lower, upper, mode) for mode in MODES)
    return (str(lower), str(upper)), expected, contracts


def _literal(ext, typ, value):
    if ext == "java" and typ.name == "char":
        return "'" + chr(value) + "'"
    if ext == "rs":
        token = f"{value}{typ.name}"
        return f"({token})" if value < 0 else token
    return str(value)


def _render(ext, source, target, form, value):
    param = form == "parameter"
    variable = form == "local"
    token = _literal(ext, source, value) if form == "literal" else "band"
    initial = hex(value) if variable and value > 255 else str(value)
    src, dst = source.name, target.name
    if ext == "java":
        binding = f"{src} band" if param else ""
        prefix = f"// 色阶\nclass Palette {{\n  static {dst} tone({binding}) {{\n"
        if variable:
            prefix += f"    {src} band = {initial};\n"
        cast, suffix = f"({dst}) {token}", ";\n  }\n}\n"
    elif ext == "go":
        binding = f"band {src}" if param else ""
        prefix = f"package ui\n// 色阶\nfunc tone({binding}) {dst} {{\n"
        if variable:
            prefix += f"    var band {src} = {initial}\n"
        cast, suffix = f"{dst}({token})", "\n}\n"
    else:
        binding = f"band: {src}" if param else ""
        prefix = f"// 色阶\nfn tone({binding}) -> {dst} {{\n"
        if variable:
            prefix += f"    let band: {src} = {initial};\n"
        cast, suffix = f"{token} as {dst}", ";\n}\n"
    prefix += "    return "
    start = len(prefix.encode())
    return prefix + cast + suffix, (start, start + len(cast.encode()))


def _specs(ext):
    types = _types(ext)
    named = {kind.name: kind for kind in types}
    aliases = []
    if ext == "go":
        octet, code = Integer("byte", 8, False), Integer("rune", 32, True)
        aliases = [(octet, named["uint16"]), (octet, named["int32"]),
                   (code, named["uint64"]), (named["int8"], code)]
    pairs = [(src, dst) for src in types for dst in types if src.bits < dst.bits]
    for src, dst in pairs + aliases:
        yield src, dst, "parameter", None, "widen"
        for value in (0, 7, -9 if src.signed else 2 ** (src.bits - 1) + 3):
            yield src, dst, "local", value, "widen"

    if ext == "java":
        for value in (-17, 0, 21):
            yield named["int"], named["long"], "literal", value, "widen"
        for dst in (named["int"], named["long"]):
            for token in ("m", "頁"):
                yield named["char"], dst, "literal", ord(token), "widen"
    if ext == "rs":
        for bits in (8, 16, 32, 64):
            for value in (-11, 11):
                yield named[f"i{bits}"], named[f"u{2*bits}"], "literal", value, "widen"
            for value in (11, 223):
                yield named[f"u{bits}"], named[f"i{2*bits}"], "literal", value, "widen"

    for src in types:
        for dst in types:
            if src.bits >= dst.bits:
                yield src, dst, "parameter", None, "same-width" if src.bits == dst.bits else "truncate"
    if ext == "go":
        for name in ("int", "uint", "uintptr"):
            native = Integer(name, None, name == "int")
            yield native, named["int64" if native.signed else "uint64"], "parameter", None, "platform"
            yield named["uint8"], native, "parameter", None, "platform"
        for dst, value in ((named["uint16"], 7), (named["int64"], -6)):
            yield Integer("untyped", None, None), dst, "literal", value, "untyped"
    if ext == "rs":
        for prefix in ("i", "u"):
            native = Integer(prefix + "size", None, prefix == "i")
            yield native, named[prefix + "128"], "parameter", None, "platform"
            yield named[prefix + "8"], native, "parameter", None, "platform"


def corpus():
    cases = []
    for ext in LANGUAGES:
        for index, (src, dst, form, value, category) in enumerate(_specs(ext)):
            domain, expected, contracts = _reference(src, dst, value)
            code, span = _render(ext, src, dst, form, value)
            if (expected is not None) != (category == "widen"):
                raise ValueError("incorrect width category")
            cases.append(Case(f"{ext}-{index:03}", "Palette." + ext, code, span, form, category,
                              src, dst, domain, expected, contracts))
    if len({(c.file, c.source, c.span) for c in cases}) != len(cases):
        raise ValueError("duplicate source position")
    return cases


def manifest(cases):
    return json.dumps([asdict(c) for c in cases], sort_keys=True, separators=(",", ":"))


def digest(cases):
    return sha256(manifest(cases).encode()).hexdigest()


def _verified():
    cases = corpus()
    if digest(cases) != FROZEN:
        raise ValueError("frozen extension manifest changed")
    return cases


def grade(case, response):
    if not isinstance(response, dict):
        return "malformed"
    offset = response.get("byteOffset")
    if (not isinstance(offset, dict) or type(offset.get("start")) is not int
            or type(offset.get("end")) is not int or (offset["start"], offset["end"]) != case.span):
        return "misaligned"
    complete, reasons = response.get("complete"), response.get("reasons")
    if type(complete) is not bool or not isinstance(reasons, list) or bool(reasons) == complete:
        return "malformed"
    if not complete:
        if case.expected is not None:
            return "unknown"
        if response.get("extension") in MODES or response.get("highOnes") in ("all", "none", "some"):
            return "partial-claim"
        return "abstained"
    if (any(type(response.get(key)) is not kind for key, kind in FIELD_TYPES.items())
            or response["extension"] not in MODES or response["highOnes"] not in ("all", "none", "some")):
        return "malformed"
    if case.expected is None:
        return "unexpected"
    return "exact" if all(response[k] == v for k, v in case.expected.items()) else "wrong"


def capture(inspector):
    """Inject the public class. Never pass an expected type, format or label."""
    records = []
    for case in _verified():
        record = {"key": case.key}
        try:
            view = inspector({case.file: case.source})
            args = case.file, *case.span
            first = deepcopy(view.at(*args, facts="extensions")["facts"]["extensions"])
            again = view.at(*args, facts="extensions")["facts"]["extensions"]
            if json.dumps(first, sort_keys=True) != json.dumps(again, sort_keys=True):
                record["unstable"] = True
            record["response"] = first
        except Exception as exc:
            record["error"] = type(exc).__name__
        records.append(record)
    return dict(sha256=FROZEN, records=records)


def score(packet):
    cases = _verified()
    if packet.get("sha256") != FROZEN:
        raise ValueError("incompatible corpus")
    keys = {case.key for case in cases}
    supplied = {}
    for item in packet["records"]:
        key = item["key"]
        if key not in keys or key in supplied:
            raise ValueError("unexpected or duplicate case ID")
        supplied[key] = item

    rows, totals, errors_by_field = [], Counter(), Counter()
    groups = {k: defaultdict(Counter) for k in ("language", "category", "form", "extension", "highOnes")}
    contracts = defaultdict(Counter)
    for case in cases:
        record = supplied.get(case.key, {"key": case.key})
        if "error" in record:
            status = "error"
        elif record.get("unstable"):
            status = "unstable"
        elif "response" not in record:
            status = "missing"
        else:
            status = grade(case, record["response"])
        totals[status] += 1
        groups["language"][case.file.split(".")[-1]][status] += 1
        groups["category"][case.category][status] += 1
        groups["form"][case.form][status] += 1
        mismatch = []
        if case.expected is not None:
            for label in ("extension", "highOnes"):
                groups[label][case.expected[label]][status] += 1
            if status == "wrong":
                mismatch = [k for k, v in case.expected.items() if record["response"][k] != v]
                errors_by_field.update(mismatch)
            # The format is a separate, explicit requirement supplied by the
            # oracle. No signedness alone implies a mismatch or a warning.
            for contract in case.contracts:
                counts = contracts[contract["effect"]]
                counts["total"] += 1
                counts["covered" if status == "exact" else "unconfirmed"] += 1
        rows.append(dict(record, category=case.category, status=status, mismatch=mismatch))
    return dict(sha256=FROZEN, positions=len(cases), totals=totals, groups=groups,
                fieldDifferences=errors_by_field, contracts=contracts, records=rows)


def evaluate(inspector):
    return score(capture(inspector))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inventory", action="store_true")
    mode.add_argument("--grade", type=Path)
    args = parser.parse_args()
    if args.inventory:
        print(manifest(_verified()), end="")
    else:
        print(json.dumps(score(json.loads(args.grade.read_bytes())), sort_keys=True, indent=2))
