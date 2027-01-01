"""Bounded WHATWG form-body recognition over an already established scalar string."""
from collections import Counter
from urllib.parse import unquote_to_bytes

from .decision_errors import Exhausted, Unsupported
from .shape_schema import digest

NOTE = ("UTF-8 form body without a URL prefix, split before decoding, preserve pair order and duplicates, "
        "literal plus represents a space, malformed UTF-8 replaced")
MAX_PAIRS = 128


def decode(text, form):
    if len(text) > 4096:
        raise Exhausted("encoded component length limit exceeded")
    if form:
        text = text.replace("+", " ")
    try:
        return unquote_to_bytes(text).decode("utf-8", errors="replace")
    except UnicodeEncodeError as exc:
        raise Unsupported("expected Unicode scalar values") from exc


def parse(text):
    if len(text) > 4096:
        raise Exhausted("form body length limit exceeded")
    pairs = []
    for part in text.split("&"):
        if not part:
            continue
        if len(pairs) >= MAX_PAIRS:
            raise Exhausted("form pair count limit exceeded")
        key, _, value = part.partition("=")
        pairs.append((decode(key, True), decode(value, True)))
    return tuple(pairs)


def _word(s):
    return type(s) is str and len(s) <= 128 and all(not 0xd800 <= ord(c) <= 0xdfff for c in s)


class Match:
    def __init__(self, test):
        self.accept = test

    def __call__(self, text):
        return self.accept(parse(text))


def bind(spec):
    from .contracts import _require, _shape
    if spec.get("mode") == "pairs":
        _shape(spec, "kind", "mode", "pairs")
        rows = spec["pairs"]
        _require(type(rows) is list and len(rows) <= MAX_PAIRS and
                 all(type(pair) is list and len(pair) == 2 and all(map(_word,pair)) for pair in rows),
                 "expected bounded ordered pairs")
        target = tuple(map(tuple,rows))
        return dict(spec,pairs=[list(pair) for pair in target]), Match(lambda pairs: pairs == target), 10
    _shape(spec, "kind", "mode", "fields", "extra")
    rows, extra = spec["fields"], spec["extra"]
    _require(spec["mode"] == "fields" and extra in ("allow","reject")
             and type(rows) is list and 1 <= len(rows) <= 32, "expected a bounded form policy")
    limits = {}
    for field in rows:
        _require(type(field) is dict, "expected a form field")
        _shape(field, "name", "minimum", "maximum")
        name, lo, hi = (field[k] for k in ("name","minimum","maximum"))
        _require(_word(name) and name not in limits and type(lo) is int and type(hi) is int
                 and 0 <= lo <= hi <= MAX_PAIRS, "expected distinct field names and valid counts")
        limits[name] = lo, hi

    def accept(pairs):
        counts = Counter(k for k,_ in pairs)
        return ((extra == "allow" or counts.keys() <= limits.keys()) and
                all(lo <= counts[key] <= hi for key,(lo,hi) in limits.items()))

    return dict(spec,fields=[field.copy() for field in rows]), Match(accept), 10 + len(rows)


def describe(options, data):
    # Keep names and values out of the report. Bind the two policies separately
    # even if they have the same number of fields.
    data["forms"] = {k:dict(mode=options[k]["mode"],tag=digest(options[k]))
                     for k in ("actual","expected") if options[k]["kind"] == "form"}
    data["assumptions"].append(NOTE)


def valid(fact, sides):
    forms = fact.get("forms")
    if type(forms) is not dict or forms.keys() != sides or NOTE not in fact["assumptions"]:
        return False
    for entry in forms.values():
        if type(entry) is not dict or entry.keys() != {"mode","tag"} or entry["mode"] not in ("pairs","fields"):
            return False
        tag = entry["tag"]
        if type(tag) is not str or len(tag) != 64 or any(c not in "0123456789abcdef" for c in tag):
            return False
    return True
