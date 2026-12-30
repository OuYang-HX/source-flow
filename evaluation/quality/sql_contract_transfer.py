"""Frozen, source-only ordinary INSERT exercises. No SQL execution."""
import hashlib
import json
from collections import Counter

# Each cell is (column token, affinity, literal, input class, logical storage).
I, T, N, R, B, Z = "INTEGER TEXT NUMERIC REAL BLOB NULL".split()
ROWS = (
    (("Ink", T, "0", I, T), ("Y", I, "'08'", T, I), ("x", I, "'Blue'", T, T)),
    (("y", R, "12", I, R), ("X", N, "'0'", T, I), ("ink", B, "'Red'", T, T)),
    (("x", B, "'32'", T, T), ("Ink", I, "'Teal'", T, T), ("Y", T, "32", I, T)),
    (("X", R, "'32'", T, R), ("y", N, "'Teal'", T, T), ("INK", B, "32", I, I)),
    (("INK", N, "NuLl", Z, Z), ("x", T, "'0'", T, T), ("Y", R, "'Gold'", T, T)),
    (("y", B, "NULL", Z, Z), ("InK", R, "null", Z, Z), ("X", I, "0", I, I)),
    (("X", I, "NULL", Z, Z), ("INK", T, "NULL", Z, Z), ("y", N, "127", I, I)),
    (("ink", N, "'009'", T, I), ("y", T, "'Lime'", T, T), ("X", B, "9", I, I)),
)
GUARDS = (
    ("x,ink", "paint(1)", ",'Red')"),
    ("x,ink", "1", ",'Red'),(2,'Blue')"),
    ("x,ink", "?", ",'Red')"),
    ("x,X", "1", ",2)"),
    ("x,ink", "1", ",'Red'); INSERT INTO dots(x,ink) VALUES(2,'Blue')"),
)


def cases():
    for n, row in enumerate(ROWS):
        sql = ("INSERT INTO dots(" if n % 2 else "iNsErT InTo DoTs (")
        columns = {}
        for col, affinity, *_ in row:
            columns[col.lower()] = len(sql.encode())
            sql += col + ", "
        sql = sql[:-2] + (") VALUES (" if n % 2 else ")\nVaLuEs(")
        starts = []
        for _, _, literal, *_ in row:
            starts.append(len(sql.encode()))
            sql += literal + ", "
        sql = sql[:-2] + ");"
        schema = {c.lower(): a for c, a, *_ in reversed(row)}
        for j, (col, _, token, given, stored) in enumerate(row):
            key = col.lower()
            for match in (True, False):
                expected = {c.lower(): [s] for c, _, _, _, s in row}
                other = {I: T, T: I, R: I, Z: T}[stored]
                expected[key] = ([other, stored] if n % 2 else [stored]) if match else [other]
                truth = dict(column=key, inputClass=given, storageClass=stored,
                             comparison="within" if match else "outside",
                             columnOffset=columns[key])
                yield question(sql, starts[j], token, schema, expected, truth)
    for cols, literal, tail in GUARDS:
        prefix = f"INSERT INTO dots({cols}) VALUES("
        schema = {"x": I, "ink": T}
        yield question(prefix + literal + tail + ";", len(prefix.encode()), literal,
                       schema, {"x": [I], "ink": [T]}, None)


def question(sql, start, token, schema, expected, truth):
    return dict(source=sql, start=start, end=start + len(token.encode()), truth=truth,
                contract=dict(table="dots", write="sqlite-ordinary-insert",
                              columns=schema, expected=expected))


def score(case, answer):
    if not isinstance(answer, dict) or not isinstance(answer.get("facts"), dict):
        return "invalid"
    fact = answer["facts"].get("storage_values")
    if case["truth"] is None:
        if fact is None or isinstance(fact, dict) and fact.get("complete") is False:
            return "guarded"
        return "unguarded"
    if not isinstance(fact, dict) or fact.get("complete") is not True:
        return "incomplete"
    truth = case["truth"]
    for key in ("column", "inputClass", "storageClass", "comparison"):
        if fact.get(key) != truth[key]:
            return key
    evidence = fact.get("evidence")
    for role, offset in (("sql-column", truth["columnOffset"]), ("sql-value", case["start"])):
        if not isinstance(evidence, list) or not any(
            isinstance(e, dict) and e.get("role") == role
            and type(e.get("byteOffset")) is int and e["byteOffset"] == offset
            for e in evidence
        ):
            return role
    return "correct"


def encode(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(encode(data)).hexdigest()


def orders(size):
    ids = list(range(size))
    return {"first": ids, "reverse": ids[::-1], "repeat": ids}


def save(path, data):
    with path.open("xb") as stream:
        stream.write(encode(data))


def run(out):
    from jstring import Inspector

    if any(out.iterdir()):
        raise ValueError("Use an empty results directory")
    bank = list(cases())
    save(out / "bank.json", bank)
    for name, indices in orders(len(bank)).items():
        records = []
        for index in indices:
            case = bank[index]
            try:
                answer = Inspector({"dots.sql": case["source"]}).assess(
                    "dots.sql", case["start"], case["end"], fact="storage_values",
                    contract=json.loads(encode(case["contract"])))
                answer = json.loads(encode(answer))
            except Exception as exc:
                answer = {"errorType": type(exc).__name__}
            records.append([index, answer])
        save(out / (name + ".json"), records)
    save(out / "summary.json", recount(out))
    return verify(out)


def recount(out):
    bank = list(cases())
    if (out / "bank.json").read_bytes() != encode(bank):
        raise ValueError("Changed questions")
    summary = {"bank": digest(bank)}
    previous = None
    stable = True
    for name, indices in orders(len(bank)).items():
        raw = (out / (name + ".json")).read_bytes()
        records = json.loads(raw)
        if encode(records) != raw or encode([i for i, _ in records]) != encode(indices):
            raise ValueError("Invalid records")
        answers = [a for _, a in sorted(records)]
        if previous is not None:
            stable &= encode(previous) == encode(answers)
        previous = answers
        counts = Counter(score(c, a) for c, a in zip(bank, answers))
        summary[name] = {"sha256": digest(records), "counts": dict(counts)}
    summary["stable"] = stable
    summary["passed"] = stable and summary["first"]["counts"] == {"correct": 48, "guarded": 5}
    return summary


def verify(out):
    summary = recount(out)
    if (out / "summary.json").read_bytes() != encode(summary):
        raise ValueError("Summary mismatch")
    return summary
