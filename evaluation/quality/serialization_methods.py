"""Independent Java serialization declaration labels on inert classroom text."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path


_INPUTS = "38a10ac684a35718c12dbea763a88894b11ce21f4157ec5734071907508e6a3e"
_LABELS = "8c73c4a7041472025eeb6b7ca840b45c4a06d8e25c2212e07f7d6e963cb844d9"
_ROLES = ("write-fields", "read-fields", "read-without-data", "write-substitute", "read-substitute")
_NAMES = ("writeObject", "readObject", "readObjectNoData", "writeReplace", "readResolve")
_FILE = "Sketch.java"
_FULL = "java.io.Serializable"
_IO = "java.io.ObjectOutputStream"
_IN = "java.io.ObjectInputStream"
_TYPES = (_IO, _IN, "", "", "")
_THROWS = ("java.io.IOException", "java.io.IOException, ClassNotFoundException",
           "java.io.ObjectStreamException", "java.io.ObjectStreamException", "java.io.ObjectStreamException")
_IMPORTS = (_FULL, _IO, _IN, "java.io.Serial", "java.io.IOException", "java.io.ObjectStreamException")


def _method(role, errors=(), *, access="private", returns=None, params=None, flags="",
            annotation="", throws="", simple=False, body=None):
    # Every nonmatching reason is written by the case author. The reference
    # never attempts to infer it from the generated method text.
    name = _NAMES[role]
    if returns is None:
        returns = "void" if role < 3 else "Object"
    if params is None:
        params = _TYPES[role] + " paper" if _TYPES[role] else ""
    if body is None:
        body = {"void": "{}", "int": "{ return 0; }", "boolean": "{ return false; }"}.get(
            returns, "{ return null; }")
    prefix = " ".join(part for part in (annotation, access, flags, returns) if part) + " "
    suffix = f"({params})" + (" throws " + throws if throws else "") + " " + body
    if simple:
        prefix, suffix = prefix.replace("java.io.", ""), suffix.replace("java.io.", "")
    return role, prefix + name + suffix, errors


def _loc(source, at, length):
    start = len(source[:at].encode())
    end = start + len(source[at:at + length].encode())
    return dict(line=source.count("\n", 0, at) + 1, byteOffset=dict(start=start, end=end))


def _example(key, methods=(), *, imports=(), marker=_FULL, public=False, name_only=False,
             extra="", crlf=False):
    newline = "\r\n" if crlf else "\n"
    pre = "// 图形" + newline + "".join(f"import {item};{newline}" for item in imports)
    head = ("public " if public else "") + f"final class Sketch implements {marker} {{"
    source = pre + head + newline + extra
    starts = []
    for r, method, errors in methods:
        starts.append((len(source) + 2, r, method, errors))
        source += "  " + method + newline
    source += "}" + newline
    cls = _loc(source, len(pre), len(source) - len(pre) - len(newline))
    declaration = _loc(source, len(pre) + head.index("Sketch"), 6)
    marker_site = _loc(source, len(pre) + head.index(marker), len(marker))
    rows = [dict(role=role, status="default" if i < 2 else "absent", matched=None, nonmatching=[])
            for i, role in enumerate(_ROLES)]
    for start, r, written, errors in starts:
        name = _NAMES[r]
        offset = written.index(name + "(")
        annotation = _loc(source, start, written.index(" ")) if written.startswith("@") else None
        item = dict(site=_loc(source, start + offset, len(name)), method=_loc(source, start, len(written)),
                    annotation=annotation)
        if errors:
            rows[r]["nonmatching"].append(dict(item, mismatches=list(errors)))
        else:
            if rows[r]["matched"] is not None:
                raise ValueError("duplicate expected match")
            rows[r].update(status="declared", matched=item)
    query = dict(id=key, file=_FILE, source=source, site=(declaration if name_only else cls)["byteOffset"],
                 name=declaration["byteOffset"])
    status = "explicit" if any(r["matched"] for r in rows) else "default"
    return query, dict(status=status, declaration=declaration, marker=marker_site, rows=rows)


def _guard(key, content="", *, header="final class Sketch implements java.io.Serializable",
           name="Sketch", prefix="", file=_FILE):
    source = "// 画布\n" + prefix + header + " {\n" + content + "\n}\n"
    offset = _loc(source, len("// 画布\n" + prefix) + header.index(name), len(name))["byteOffset"]
    return dict(id="guard-" + key, file=file, source=source, site=offset, name=offset), dict(
        status="unknown", declaration=None, marker=None, rows=[])


def _cases():
    yield _example("bare")
    yield _example("simple-marker", imports=(_FULL,), marker="Serializable", name_only=True)
    yield _example("ordinary-method", extra="  private void outline() {}\n")
    yield _example("comment-only", extra="  /* private void readObjectNoData() {} */\n")
    yield _example("all", [_method(i, throws=_THROWS[i], annotation="@java.io.Serial") for i in range(5)],
                   public=True, crlf=True)
    yield _example("all-imported", [_method(i, throws=_THROWS[i], simple=True, annotation="@Serial")
                                    for i in reversed(range(5))],
                   imports=_IMPORTS, marker="Serializable", name_only=True)
    yield _example("only-replacements", [_method(3), _method(4, body="{ return this; }")])
    yield _example("only-fields", [_method(0), _method(1)])
    yield _example("boundary", [_method(2)], extra="".join(f"  void point{i}() {{}}\n" for i in range(31)))
    for i in range(5):
        yield _example(f"plain-{i}", [_method(i)], name_only=i % 2 == 0)
        yield _example(f"qualified-{i}", [_method(i, returns="void" if i < 3 else "java.lang.Object",
                                                 flags="final", throws=_THROWS[i], annotation="@java.io.Serial()")])
        yield _example(f"imports-{i}", [_method(i, simple=True, annotation="@Serial")],
                       imports=_IMPORTS, marker="Serializable", public=True)
        yield _example(f"static-{i}", [_method(i, ("static",), flags="static")])
        yield _example(f"result-{i}", [_method(i, ("result",), returns="int" if i < 3 else "String")])
        yield _example(f"parameter-{i}", [_method(i, ("parameters",), params="int width")], name_only=True)
        yield _example(f"multiple-{i}", [_method(i, ("parameters",), params="int width, int height")])
        yield _example(f"mixed-{i}", [_method(i, ("parameters",), params="int px"), _method(i),
                                      _method(i, ("parameters",), params="String label")], crlf=True)
        yield _example(f"multi-error-{i}", [
            _method(i, (("static", "access", "result", "parameters") if i < 3
                        else ("static", "result", "parameters")), flags="static", access="public",
                    returns="boolean", params="int px")])
        for access in ("public", "protected", ""):
            yield _example(f"access-{i}-{access}", [
                _method(i, ("access",) if i < 3 else (), access=access)
            ], name_only=access == "")
    for i in range(2):
        yield _example(f"wrong-stream-{i}", [_method(i, ("parameters",), params=_TYPES[1 - i] + " paper")])
        yield _example(f"no-args-{i}", [_method(i, ("parameters",), params="")])
        yield _example(f"array-{i}", [_method(i, ("parameters",), params=_TYPES[i] + "[] channels")])
        yield _example(f"varargs-{i}", [_method(i, ("parameters",), params=_TYPES[i] + "... channels")])
        yield _example(f"final-param-{i}", [_method(i, params="final " + _TYPES[i] + " paper")])
        yield _example(f"annotated-static-{i}", [
            _method(i, ("static",), flags="static", annotation="@java.io.Serial")
        ])
    yield _example("self-return", [_method(4, ("result",), returns="Sketch", body="{ return this; }")])
    yield _example("imported-object", [_method(3, body="{ return this; }")], imports=("java.lang.Object",))
    yield _example("partial-read-throws", [_method(1, throws="java.io.IOException")])
    yield _example("read-throws-order", [_method(1, throws="java.lang.ClassNotFoundException, java.io.IOException")])
    yield _example("mixed-validity", [_method(1, ("access",), access="public"), _method(2), _method(3),
                                      _method(0, ("parameters",), params="java.io.OutputStream channel")])

    yield _guard("no-marker", header="final class Sketch")
    yield _guard("not-final", header="class Sketch implements java.io.Serializable")
    yield _guard("abstract", header="abstract class Sketch implements java.io.Serializable")
    yield _guard("super", header="final class Sketch extends Object implements java.io.Serializable")
    yield _guard("unresolved-super", header="final class Sketch extends Canvas implements java.io.Serializable")
    yield _guard("missing-marker-import", header="final class Sketch implements Serializable")
    yield _guard("wildcard", prefix="import java.io.*;\n", header="final class Sketch implements Serializable")
    yield _guard("foreign-marker", header="final class Sketch implements art.Serializable")
    yield _guard("external", header="final class Sketch implements java.io.Externalizable")
    yield _guard("two-interfaces", header="final class Sketch implements java.io.Serializable, Runnable")
    yield _guard("type-parameter", header="final class Sketch<T> implements java.io.Serializable")
    yield _guard("owner-shadow", header="final class Object implements java.io.Serializable", name="Object")
    yield _guard("package-shadow", header="final class java implements java.io.Serializable", name="java")
    yield _guard("second-type", prefix="final class ObjectInputStream {}\n")
    yield _guard("nested-type", "static final class Serializable {}")
    yield _guard("inner-input", "static final class ObjectInputStream {}\nprivate void readObject(ObjectInputStream p) {}")
    yield _guard("wild-import", prefix="import java.lang.*;\n")
    yield _guard("foreign-input", "private void readObject(ObjectInputStream p) {}", prefix="import art.ObjectInputStream;\n")
    yield _guard("missing-input", "private void readObject(ObjectInputStream p) {}")
    yield _guard("missing-annotation", "@Serial private void readObjectNoData() {}")
    yield _guard("unknown-annotation", "@Guide private void readObjectNoData() {}")
    yield _guard("generic-method", "private <T> void writeObject(T sample) {}")
    yield _guard("duplicate", "private void readObjectNoData() {}\npublic int readObjectNoData() {return 0;}")
    yield _guard("duplicate-qualified", "private void writeObject(ObjectOutputStream p) {}\n"
                 "private void writeObject(java.io.ObjectOutputStream q) {}", prefix="import java.io.ObjectOutputStream;\n")
    yield _guard("duplicate-array", "private void readObject(int... sizes) {}\nprivate void readObject(int[] data) {}")
    yield _guard("duplicate-name", "private void writeObject(int x, int x) {}")
    yield _guard("throws", "private void readObject(java.io.ObjectInputStream p) throws Exception {}")
    yield _guard("wrong-file", header="public final class Sketch implements java.io.Serializable", file="Other.java")
    yield _guard("nonempty-body", "private void readObjectNoData() { int width = 1; }")
    yield _guard("static-this", "static Object readResolve() {return this;}")
    yield _guard("native", "private native void readObjectNoData();")
    yield _guard("constructor", "Sketch() {}")
    yield _guard("method-budget", "\n".join(f"void point{i}() {{}}" for i in range(33)))
    yield _guard("argument-budget", "private void writeObject(" + ", ".join(f"int v{i}" for i in range(9)) + ") {}")
    yield _guard("source-budget", "/*" + "-" * 16384 + "*/")


def _encode(row):
    return (json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _digest(value):
    return sha256(_encode(value)).hexdigest()


def register():
    cases = list(_cases())
    queries, labels = [q for q, _ in cases], {q["id"]: l for q, l in cases}
    if len(labels) != len(cases) or len({_digest((q["file"], q["source"], q["site"])) for q in queries}) != len(cases):
        raise ValueError("duplicate case")
    hashes = [_digest(queries), _digest(labels)]
    if hashes != [_INPUTS, _LABELS]:
        raise ValueError(f"registration changed {hashes}")
    rows = [r for l in labels.values() for r in l["rows"]]
    evidence = [e for r in rows for e in ([r["matched"]] if r["matched"] else []) + r["nonmatching"]]
    inventory = dict(inputs=_INPUTS, labels=_LABELS, cases=len(cases),
                     status=dict(Counter(l["status"] for l in labels.values())),
                     roles=dict(Counter(r["status"] for r in rows)),
                     nonmatching=sum(len(r["nonmatching"]) for r in rows),
                     nonmatchingOnly=sum(bool(r["nonmatching"]) and not r["matched"] for r in rows),
                     annotations=sum(bool(e["annotation"]) for e in evidence))
    return dict(inventory=inventory, queries=queries, labels=labels)


def _read(view, q, mode):
    file = q["file"]
    if mode == "public":
        return view.at(file, **q["site"], facts="serialization_methods")["facts"]["serialization_methods"]
    ev = view.evaluator
    node = ev.exact_node(file, **q["site"])
    if mode == "old":
        primary = view.at(file, **q["site"], facts="syntax,symbols,serial_fields")
        at_name = view.at(file, **q["name"], facts="serial_fields")
        owner = ev.exact_node(file, **q["name"]).parent
        names = {item.child_by_field_name("name").text.decode()
                 for item in owner.child_by_field_name("body").named_children if item.type == "method_declaration"}
        return dict(primary=primary, atName=at_name, spelling=[name in names for name in _NAMES])
    from jstring.serialization_methods import describe
    return describe(view._ensure_flow(), file, node, view._unit(ev.root_of(file), "java"))


def _baseline(answer, label, counts):
    primary = answer["primary"]["facts"]
    counts["fieldsAtSelection"] += bool(primary["serial_fields"]["complete"])
    counts["fieldsAtName"] += bool(answer["atName"]["facts"]["serial_fields"]["complete"])
    counts["methodReport"] += any(r.get("kind") == "serialization-methods" for r in primary.values())
    if label["status"] == "unknown":
        counts["outside"] += 1
        return
    for found, row in zip(answer["spelling"], label["rows"], strict=True):
        truth = row["matched"] is not None
        counts["truePositive" if found and truth else "falsePositive" if found else
               "falseNegative" if truth else "trueNegative"] += 1


def _score(answer, q, label, counts):
    guard = label["status"] == "unknown"
    ok = (answer.get("kind") == "serialization-methods"
          and answer.get("byteOffset") == q["site"] and answer.get("line") == 1 + q["source"].encode().count(
              b"\n", 0, q["site"]["start"])
          and answer.get("complete") is (not guard)
          and bool(answer.get("reasons")) == guard and (guard or bool(answer.get("assumptions")))
          and all(key in answer and answer[key] == item for key, item in label.items()))
    counts[label["status"] + ("Exact" if ok else "Failed")] += 1
    observed = answer.get("rows", [])
    for i, row in enumerate(label["rows"]):
        got = observed[i] if i < len(observed) else {}
        if got == row:
            counts["rowExact"] += 1
        elif not got:
            counts["rowUnknown"] += 1
        elif got.get("status") != row["status"]:
            counts["rowDirectionError"] += 1
        else:
            counts["rowEvidenceError"] += 1
    return ok


def replay(data, mode, reverse=False):
    from jstring.inspection import Inspector

    counts, cases = Counter(), {}
    for q in reversed(data["queries"]) if reverse else data["queries"]:
        label = data["labels"][q["id"]]
        view = Inspector({q["file"]: q["source"]})
        answer = _read(view, q, mode)
        if mode == "old":
            _baseline(answer, label, counts)
            ok = answer["primary"].get("byteOffset") == q["site"] and answer["atName"].get("byteOffset") == q["name"]
        else:
            ok = _score(answer, q, label, counts)
        if _read(view, q, mode) != answer:
            counts["repeatChanged"] += 1
            ok = False
        cases[q["id"]] = dict(ok=ok, response=answer)
    return dict(inventory=data["inventory"], counts=dict(counts), digest=_digest(cases), cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "old", "typed", "public"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--verify", type=Path)
    args = parser.parse_args()
    ledger = register()
    result = ledger if args.mode == "freeze" else replay(ledger, args.mode, args.reverse)
    raw = _encode(result)
    with args.output.open("xb") as file:
        file.write(raw)
    print(json.dumps({k: v for k, v in result.items() if k in {"inventory", "counts", "digest"}}, sort_keys=True))
    if args.verify and args.verify.read_bytes() != raw:
        raise SystemExit("full output differs")
    if any(not row["ok"] for row in result.get("cases", {}).values()):
        raise SystemExit("review recorded discrepancies")


if __name__ == "__main__":
    main()
