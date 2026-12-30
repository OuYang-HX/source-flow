"""Source-only Java lexical observations, with labels attached by hand.

The author supplies each occurrence, binding, containing span and initializer.
The renderer strips markup. It does no Java parsing, lookup or flow analysis.
Use freeze, predict and score in separate invocations. See scope_oracle.md.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import re
from textwrap import dedent
from time import perf_counter_ns

# One independent draw before measurement. Assign entire exercises per stratum.
_DRAW = "67f345accbf3da1747ef8f331a746b42"
_KEYS = ("name", "kind", "declaration", "scope", "initializer", "stable", "reads", "writes")
_FACTS = ("symbols", "scoped_symbols")
_HEADER = """// 画板练习 · 尺寸
class Canvas {
    int shade;
    Object note;
    static int margin;
    void mark(Object item) {}
"""
_TAG = re.compile(r"\[\[([^\[\]]+)\]\]")


def _plans():
    # Structural variations inspired by the cited JLS examples. No upstream source.
    yield "jls/initializer-assignment", """
    void draw() [[{m]]
        int [[v:a:shade:m]] = [[+a]]([[w:a]] = 7) + 1[[-a]];
        mark([[r:a]]);
        mark(this.[[?:field:shade]]);
    [[}m]]"""
    yield "jls/next-declarator", """
    void draw() [[{m]]
        int [[s:a:width:m]] = [[+a]]3[[-a]], [[s:b:height:m]] = [[+b]][[r:a]] + 5[[-b]];
        mark([[r:b]] - [[r:a]]);
    [[}m]]"""
    yield "jls/static-qualified", """
    void draw() [[{m]]
        int [[s:a:margin:m]] = [[+a]]6[[-a]];
        mark(Canvas.[[?:field:margin]] + [[r:a]]);
        Canvas.[[?:field:margin]] = [[r:a]];
    [[}m]]"""
    yield "jls/disjoint-scopes", """
    void draw() [[{m]]
        [[{f]] int [[s:a:level:f]] = [[+a]]2[[-a]]; mark([[r:a]]); [[}f]]
        [[{g]] int [[v:b:level:g]] = [[+b]]4[[-b]]; --[[u:b]]; mark([[r:b]]); [[}g]]
    [[}m]]"""

    # Direct lexical controls. The supplied writes include skipped arms.
    yield "access/blank-and-branch", """
    void draw(boolean [[p:t:wide:m]]) [[{m]]
        int [[b:x:length:m]];
        if ([[r:t]]) [[{l]] [[w:x]] = 3; [[}l]] else [[{r]] [[w:x]] = 5; [[}r]]
        mark([[r:x]]);
    [[}m]]"""
    yield "access/read-modify-write", """
    void draw(int [[p:a:rows:m]]) [[{m]]
        int [[v:b:step:m]] = [[+b]][[r:a]] + 1[[-b]];
        [[u:a]] += [[u:b]]++;
        ++[[u:b]];
        mark([[r:a]] + [[r:b]]);
    [[}m]]"""
    yield "access/false-branch", """
    void draw() [[{m]]
        int [[v:x:width:m]] = [[+x]]7[[-x]];
        if (false) [[{f]] [[w:x]] = 9; [[}f]]
        int [[s:y:area:m]] = [[+y]]([[r:x]] * [[r:x]])[[-y]];
        mark([[r:y]]);
    [[}m]]"""
    yield "access/array-element", """
    void draw(int [[p:r:row:m]]) [[{m]]
        int[] [[s:i:sizes:m]] = [[+i]]{4, 6}[[-i]];
        [[r:i]][0] = [[r:r]];
        [[r:i]][1] += [[r:i]][0];
        mark([[r:i]]);
    [[}m]]"""

    yield "catch/siblings", """
    void draw() [[{m]]
        try [[{t]] mark(1); [[}t]]
        catch (IllegalStateException [[e:a:note:l]]) [[{l]]
            mark([[r:a]]);
        [[}l]]
        catch (IllegalArgumentException [[e:b:note:r]]) [[{r]]
            [[w:b]] = null;
            mark([[r:b]]);
        [[}r]]
        mark([[?:field:note]]);
    [[}m]]"""
    yield "catch/three-handlers", """
    void draw() [[{m]]
        try [[{t]] mark(5); [[}t]]
        catch (ArithmeticException [[e:x:tag:f]]) [[{f]] mark([[r:x]]); [[}f]]
        catch (IllegalStateException [[e:y:tag:g]]) [[{g]]
            Object [[s:p:copy:g]] = [[+p]][[r:y]][[-p]];
            mark([[r:p]]);
        [[}g]]
        catch (RuntimeException [[e:z:tag:h]]) [[{h]] mark([[r:z]]); [[}h]]
    [[}m]]"""
    yield "catch/free-name", """
    void draw() [[{m]]
        try [[{t]]
            int [[s:a:item:t]] = [[+a]]3[[-a]];
            mark([[r:a]]);
        [[}t]] catch (RuntimeException [[e:b:item:c]]) [[{c]]
            mark([[r:b]]);
        [[}c]]
        int [[v:d:item:m]] = [[+d]]7[[-d]];
        [[u:d]] += 2;
        mark([[r:d]]);
    [[}m]]"""
    yield "catch/final-and-mutable", """
    void draw() [[{m]]
        try [[{t]] mark([[?:field:note]]); [[}t]]
        catch (final IllegalArgumentException [[e:f:note:a]]) [[{a]]
            mark(this.[[?:field:note]]);
            mark([[r:f]]);
        [[}a]] catch (RuntimeException [[e:s:note:b]]) [[{b]]
            if ([[r:s]] != null) [[{i]] [[w:s]] = null; [[}i]]
            mark([[r:s]]);
        [[}b]]
    [[}m]]"""

    yield "finally/sharing", """
    void draw() [[{m]]
        int [[v:x:angle:m]] = [[+x]]5[[-x]];
        try [[{t]] [[u:x]]++; [[}t]]
        catch (RuntimeException [[e:e:reason:c]]) [[{c]] [[w:x]] = 1; mark([[r:e]]); [[}c]]
        finally [[{f]] [[u:x]] += 9; [[}f]]
        mark([[r:x]]);
    [[}m]]"""
    yield "finally/three-locals", """
    void draw() [[{m]]
        try [[{t]] int [[s:x:level:t]] = [[+x]]6[[-x]]; mark([[r:x]]); [[}t]]
        catch (RuntimeException [[e:y:level:c]]) [[{c]] mark([[r:y]]); [[}c]]
        finally [[{f]] int [[v:z:level:f]] = [[+z]]2[[-z]]; [[u:z]]--; mark([[r:z]]); [[}f]]
    [[}m]]"""
    yield "finally/return", """
    int draw(int [[p:x:edge:m]]) [[{m]]
        try [[{t]] return [[r:x]]; [[}t]]
        catch (RuntimeException [[e:y:note:c]]) [[{c]]
            mark([[r:y]]);
            return 0;
        [[}c]]
        finally [[{f]] [[w:x]] = 9; mark([[?:field:note]]); [[}f]]
    [[}m]]"""
    yield "finally/blank-assignment", """
    void draw() [[{m]]
        int [[b:x:height:m]];
        try [[{t]] mark(8); [[}t]]
        catch (IllegalArgumentException [[e:a:reason:a]]) [[{a]] mark([[r:a]]); [[}a]]
        catch (RuntimeException [[e:b:reason:b]]) [[{b]] mark([[r:b]]); [[}b]]
        finally [[{f]] [[w:x]] = 7; [[}f]]
        mark([[r:x]]);
    [[}m]]"""


    # A label alone introduces no local-variable scope.
    yield "labels/reentry", """
    void draw(int [[p:k:row:m]]) [[{m]]
        switch ([[r:k]]) [[{s]]
            case 1:
                int [[v:x:width:s]] = [[+x]]8[[-x]];
                mark([[r:x]]);
                break;
            case 2:
                [[w:x]] = 3;
                mark([[r:x]]);
                break;
            default: mark(0);
        [[}s]]
    [[}m]]"""
    yield "labels/fallthrough", """
    void draw(int [[p:k:option:m]]) [[{m]]
        switch ([[r:k]]) [[{s]]
            case 0:
                int [[b:x:depth:s]];
                [[w:x]] = 2;
                mark([[r:x]]);
            case 1:
                [[w:x]] = 7;
                [[u:x]] += [[r:k]];
                mark([[r:x]]);
        [[}s]]
    [[}m]]"""
    yield "labels/default-first", """
    void draw(int [[p:k:mode:m]]) [[{m]]
        switch ([[r:k]]) [[{s]]
            default:
                int [[v:x:shade:s]] = [[+x]]3[[-x]];
                mark([[r:x]]);
                break;
            case 8:
                [[w:x]] = this.[[?:field:shade]];
                mark([[r:x]]);
        [[}s]]
        mark([[?:field:shade]]);
    [[}m]]"""
    yield "labels/multiple-labels", """
    void draw(int [[p:k:option:m]]) [[{m]]
        switch ([[r:k]]) [[{s]]
            case 4:
            case 5:
                int [[v:d:depth:s]] = [[+d]][[r:k]][[-d]];
                mark([[r:d]]);
                break;
            default:
                int [[v:h:height:s]] = [[+h]]4[[-h]];
                mark([[r:h]]);
        [[}s]]
    [[}m]]"""

    yield "braces/sibling-arms", """
    void draw(int [[p:k:size:m]]) [[{m]]
        switch ([[r:k]]) [[{s]]
            case 0: [[{a]] int [[s:x:edge:a]] = [[+x]]3[[-x]]; mark([[r:x]]); break; [[}a]]
            case 1: [[{b]] int [[v:y:edge:b]] = [[+y]]1[[-y]]; [[u:y]]++; mark([[r:y]]); break; [[}b]]
        [[}s]]
    [[}m]]"""
    yield "braces/prefix-field", """
    void draw(int [[p:k:row:m]]) [[{m]]
        switch ([[r:k]]) [[{s]]
            case 2: [[{a]]
                mark([[?:field:shade]]);
                int [[s:x:shade:a]] = [[+x]]2[[-x]];
                mark([[r:x]]);
            [[}a]]
            default: [[{b]]
                int [[s:y:shade:b]] = [[+y]]this.[[?:field:shade]][[-y]];
                mark([[r:y]]);
            [[}b]]
        [[}s]]
        mark([[?:field:shade]]);
    [[}m]]"""
    yield "braces/reuse-after", """
    void draw(int [[p:k:mode:m]]) [[{m]]
        switch ([[r:k]]) [[{s]]
            case 1: [[{a]] int [[s:x:indent:a]] = [[+x]]4[[-x]]; mark([[r:x]]); [[}a]] break;
            default: [[{b]] int [[b:y:indent:b]]; [[w:y]] = 5; mark([[r:y]]); [[}b]]
        [[}s]]
        int [[s:z:indent:m]] = [[+z]]8[[-z]];
        mark([[r:z]]);
    [[}m]]"""
    yield "braces/shared-owner", """
    void draw(int [[p:k:mode:m]]) [[{m]]
        int [[v:d:area:m]] = [[+d]]0[[-d]];
        switch ([[r:k]]) [[{s]]
            case 0: [[{a]]
                int [[s:x:mult:a]] = [[+x]]3[[-x]];
                [[u:d]] += [[r:x]];
                break;
            [[}a]]
            default: [[{b]]
                int [[s:y:mult:b]] = [[+y]]2[[-y]];
                [[w:d]] = [[r:y]];
            [[}b]]
        [[}s]]
        mark([[r:d]]);
    [[}m]]"""

    yield "shadow/field-before", """
    void draw() [[{m]]
        [[?:field:shade]] = 3;
        mark([[?:field:shade]]);
        int [[v:x:shade:m]] = [[+x]]this.[[?:field:shade]][[-x]];
        [[u:x]]++;
        mark([[r:x]]);
    [[}m]]"""
    yield "shadow/qualified-store", """
    void draw(int [[p:x:shade:m]]) [[{m]]
        this.[[?:field:shade]] = [[r:x]];
        [[w:x]] = this.[[?:field:shade]] + 1;
        mark([[r:x]]);
    [[}m]]"""
    yield "shadow/call-spelling", """
    void draw() [[{m]]
        int [[s:x:mark:m]] = [[+x]]9[[-x]];
        [[?:method:mark]]([[r:x]]);
        this.[[?:method:mark]]([[r:x]]);
    [[}m]]"""
    yield "shadow/separate-depths", """
    void draw(boolean [[p:flag:dim:m]]) [[{m]]
        if ([[r:flag]]) [[{outer]]
            [[{inner]] int [[s:d:shade:inner]] = [[+d]]4[[-d]]; mark([[r:d]]); [[}inner]]
            mark([[?:field:shade]]);
        [[}outer]]
        int [[v:y:shade:m]] = [[+y]]8[[-y]];
        this.[[?:field:shade]] = ++[[u:y]];
    [[}m]]"""

    yield "mixed/handler-switch", """
    void draw(int [[p:k:level:m]]) [[{m]]
        try [[{t]] mark([[r:k]]); [[}t]]
        catch (RuntimeException [[e:n:note:c]]) [[{c]]
            switch ([[r:k]]) [[{s]]
                case 1: mark([[r:n]]); break;
                default: [[w:n]] = null;
            [[}s]]
            mark([[r:n]]);
        [[}c]]
    [[}m]]"""
    yield "mixed/switch-handler", """
    void draw(int [[p:k:option:m]]) [[{m]]
        switch ([[r:k]]) [[{s]]
            case 3:
                try [[{t]] mark(8); [[}t]]
                catch (RuntimeException [[e:n:note:c]]) [[{c]] mark([[r:n]]); [[}c]]
                break;
            default: [[{d]]
                Object [[s:x:note:d]] = [[+x]]this.[[?:field:note]][[-x]];
                mark([[r:x]]);
            [[}d]]
        [[}s]]
    [[}m]]"""
    yield "mixed/nested-handler", """
    void draw() [[{m]]
        try [[{t]] mark(1); [[}t]]
        catch (RuntimeException [[e:o:outer:c]]) [[{c]]
            try [[{u]] mark([[r:o]]); [[}u]]
            catch (IllegalStateException [[e:i:inner:d]]) [[{d]]
                [[w:o]] = [[r:i]];
                mark([[r:o]]);
            [[}d]]
            finally [[{f]] mark([[r:o]]); [[}f]]
        [[}c]]
    [[}m]]"""
    yield "mixed/sequential-switches", """
    void draw(int [[p:k:mode:m]]) [[{m]]
        switch ([[r:k]]) [[{s]]
            case 1: int [[v:a:side:s]] = [[+a]]2[[-a]]; mark([[r:a]]); break;
        [[}s]]
        switch ([[r:k]]) [[{t]]
            case 2: int [[v:b:side:t]] = [[+b]]3[[-b]]; mark([[r:b]]); break;
            case 3: [[w:b]] = 5; mark([[r:b]]);
        [[}t]]
    [[}m]]"""


    yield "references/nested-index", """
    void draw(int[] [[p:a:levels:m]], int [[p:i:index:m]]) [[{m]]
        [[r:a]][[[u:i]]++] += [[r:i]];
        mark([[r:a]]);
    [[}m]]"""
    yield "references/conditional-tails", """
    void draw(boolean [[p:f:dark:m]]) [[{m]]
        int [[v:x:level:m]] = [[+x]]3[[-x]];
        int [[s:y:shade:m]] = [[+y]][[r:f]] ? [[u:x]]++ : --[[u:x]][[-y]];
        mark([[r:y]] - [[r:x]]);
    [[}m]]"""
    yield "references/non-ascii", """
    void draw() [[{m]]
        final int [[s:x:宽度:m]] = [[+x]]11[[-x]];
        int [[v:y:높이:m]] = [[+y]][[r:x]] + 1[[-y]];
        [[u:y]] *= [[r:x]];
        mark([[r:y]]);
    [[}m]]"""
    yield "references/try-finally", """
    void draw(int [[p:k:mode:m]]) [[{m]]
        int [[v:x:unit:m]] = [[+x]]4[[-x]];
        try [[{a]] mark([[r:x]]); [[}a]]
        finally [[{b]]
            int [[s:y:step:b]] = [[+y]][[r:k]][[-y]];
            [[w:x]] = [[r:y]];
        [[}b]]
        mark([[r:x]]);
    [[}m]]"""

    # No positive answers about these selected bindings are required or allowed.
    yield "nested/captured", """
    void draw() {
        int [[?:lambda:unit]] = 4;
        Runnable sketch = () -> mark([[?:lambda:unit]]);
        mark([[?:lambda:unit]]);
    }"""
    yield "nested/typed-parameter", """
    void draw() {
        java.util.function.IntUnaryOperator step =
            (int [[?:lambda:width]]) -> [[?:lambda:width]] + 1;
    }"""
    yield "nested/local-class", """
    void draw() {
        int [[?:nested:tone]] = 2;
        class Brush { int value() { return [[?:nested:tone]]; } }
        mark([[?:nested:tone]]);
    }"""
    yield "nested/anonymous", """
    void draw() {
        int [[?:nested:height]] = 2;
        Runnable sketch = new Runnable() {
            public void run() { mark([[?:nested:height]]); }
        };
        mark([[?:nested:height]]);
    }"""

    yield "unsupported/resource", """
    void draw() throws Exception {
        try (AutoCloseable [[?:resource:page]] = null) { mark([[?:resource:page]]); }
    }"""
    yield "unsupported/resource-list", """
    void draw() throws Exception {
        try (AutoCloseable [[?:resource:front]] = null;
             AutoCloseable [[?:resource:back]] = [[?:resource:front]]) {
            mark([[?:resource:back]]);
        }
    }"""
    yield "unsupported/pattern", """
    void draw(Object entry) {
        if (entry instanceof String [[?:pattern:text]]) {
            mark([[?:pattern:text]]);
        }
    }"""
    yield "unsupported/pattern-guard", """
    void draw(Object entry) {
        if (!(entry instanceof Integer [[?:pattern:height]])) return;
        mark([[?:pattern:height]]);
    }"""


def encode(data):
    return (json.dumps(data, ensure_ascii=True, allow_nan=False, sort_keys=True, separators=(",", ":"))
            + "\n").encode()


def digest(data):
    return sha256(encode(data)).hexdigest()


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _render(family, annotated):
    """Remove explicit span tags and substitute spelling by author-supplied ID."""
    source = _HEADER
    bindings, positions, start, spans = {}, [], {}, {}
    annotated = dedent(annotated).strip()
    cursor = 0

    def here():
        return len(source.encode())

    def site(begin, end):
        line = 1 + source.encode()[:begin].count(b"\n")
        return dict(line=line, byteOffset=dict(start=begin, end=end))

    for match in _TAG.finditer(annotated):
        source += annotated[cursor:match.start()]
        cursor, tag = match.end(), match[1]
        if tag[0] in "{}+-":
            key = ("scope/" if tag[0] in "{}" else "init/") + tag[1:]
            if tag[0] in "{+":
                _require(key not in start and key not in spans, "duplicate opening span")
                start[key] = here()
                if tag[0] == "{":
                    source += "{"
            else:
                if tag[0] == "}":
                    source += "}"
                spans[key] = site(start.pop(key), here())
            continue
        role, key, *info = tag.split(":")
        _require(role in {"s", "v", "b", "p", "e", "r", "w", "u", "?"}, "bad occurrence")
        if role == "?":
            spelling, = info
        elif role in {"r", "w", "u"}:
            _require(not info, "invalid reference")
            spelling = bindings[key]["name"]
        else:
            spelling, block = info
            _require(key not in bindings, "duplicate authored identity")
            bindings[key] = dict(name=spelling, block=block, role=role, reads=[], writes=[])
        _require(spelling.isidentifier(), "expected a plain name")
        point = site(here(), here() + len(spelling.encode()))
        source += spelling
        positions.append((point, role, key))
        if role == "?":
            continue
        record = bindings[key]
        if role in {"r", "u"}:
            record["reads"].append(point)
        if role in {"w", "u", "s", "v"}:
            record["writes"].append(point)
        if role not in {"r", "w", "u"}:
            record["declaration"] = point
    source += annotated[cursor:] + "\n}\n"
    _require(not start and "[[" not in source and "]]" not in source, "unbalanced tags")
    for key, item in bindings.items():
        role = item.pop("role")
        item["scope"] = spans["scope/" + item.pop("block")]
        item["kind"] = "parameter" if role in {"p", "e"} else "local"
        item["stable"] = role == "s"
        if role in {"s", "v"}:
            item["initializer"] = spans["init/" + key]
        if item["stable"]:
            _require(item["writes"] == [item["declaration"]], "unstable example mislabeled")
    rows = []
    for i, (point, role, identity) in enumerate(positions):
        key = f"{family}/{i:02d}"
        question = dict(file="Canvas.java", source=source, key=key, **point["byteOffset"])
        meaning = {"s": "initialized", "v": "initialized", "b": "blank",
                   "p": "formal", "e": "catch", "r": "read", "w": "write", "u": "update"}
        label = dict(key=key, selected=point, role=meaning.get(role, identity))
        if role == "?":
            label["expected"] = None
        else:
            label["expected"] = deepcopy(bindings[identity])
            label["isRead"] = role in {"r", "u"}
            label["isWrite"] = role in {"s", "v", "w", "u"}
        rows.append((question, label))
    return rows


def inventory(questions, labels):
    _require(len(questions) == len(labels), "inconsistent labels")
    families = {q["key"].rsplit("/", 1)[0] for q in questions}
    _require(len({q["key"] for q in questions}) == len(questions), "repeated key")
    _require(all(q["key"] == y["key"] for q, y in zip(questions, labels)), "queries out of order")
    modeled = [y for y in labels if y["expected"] is not None]
    return dict(requests=len(labels), families=len(families), local=len(modeled),
                controls=len(labels) - len(modeled), stable=sum(y["expected"]["stable"] for y in modeled),
                read=sum(y["isRead"] for y in modeled), write=sum(y["isWrite"] for y in modeled),
                roles=Counter(y["role"] for y in labels), inputs=digest(questions), labels=digest(labels))


def freeze():
    """One complete family from each fixed neighboring pair in either split."""
    sets = {"development": ([], []), "holdout": ([], [])}
    plans = list(_plans())
    _require(len(plans) == len({name for name, _ in plans}) == 44, "changed exercise list")
    for i in range(0, len(plans), 2):
        pair = plans[i:i+2]
        _require(pair[0][0].split("/")[0] == pair[1][0].split("/")[0], "bad pair")
        if int(digest([_DRAW, i // 2])[-1], 16) & 1:
            pair.reverse()
        for (family, plan), (questions, labels) in zip(pair, sets.values(), strict=True):
            for question, label in _render(family, plan):
                questions.append(question)
                labels.append(label)
    _require(sum(len(a) for a, b in sets.values()) == 271, "changed selection count")
    sources = [{q["source"] for q in questions} for questions, _ in sets.values()]
    _require(not sources[0] & sources[1] and all(len(s) == 22 for s in sources), "duplicate source")
    return sets


def _predict_one(view, q, fact):
    file, start, end = q["file"], q["start"], q["end"]
    node = view.evaluator.exact_node(file, start, end)
    result = view.at(file, start, end, facts=fact)
    return dict(node=node.type if node is not None else None,
                exact=node is not None and node.byte_range == (start, end),
                clean=node is not None and not view.evaluator.root_of(file).has_error,
                file=result["file"], line=result.get("line"), byteOffset=result.get("byteOffset"),
                answer=result["facts"][fact])


def predict(questions, fact, *, reverse=False, times=None):
    """Only reads questions. The first answer survives repeat instability."""
    from jstring import Inspector

    _require(fact in _FACTS, "invalid symbol query")
    rows, cached, view = [], None, None
    first, repeat = 0, 0
    begin = perf_counter_ns()
    for q in reversed(questions) if reverse else questions:
        pair = q["file"], q["source"]
        if pair != cached:
            cached = pair
            view = Inspector({pair[0]: pair[1]})

        def ask():
            try:
                return _predict_one(view, q, fact)
            except Exception as exc:
                return dict(error=type(exc).__name__)

        start = perf_counter_ns()
        record = ask()
        first += perf_counter_ns() - start
        start = perf_counter_ns()
        again = ask()
        repeat += perf_counter_ns() - start
        row = dict(key=q["key"], first=record, same=encode(record) == encode(again))
        if not row["same"]:
            row["again"] = again
        rows.append(row)
    if reverse:
        rows.reverse()
    if times is not None:
        times.update(firstNs=first, repeatNs=repeat, wallNs=perf_counter_ns() - begin)
    return dict(fact=fact, inputs=digest(questions), rows=rows)


def _grade(label, row):
    result, expected = row["first"], label["expected"]
    if "error" in result:
        return "error", []
    if (result.get("node") != "identifier" or result.get("exact") is not True or result.get("clean") is not True
            or result.get("file") != "Canvas.java" or any(encode(result.get(k)) != encode(v)
                                                        for k, v in label["selected"].items())):
        return "wrong-selection", []
    report = result.get("answer")
    if type(report) is not dict:
        return "schema", []
    symbols, reasons = report.get("symbols"), report.get("reasons")
    if report.get("complete") is False:
        if (type(reasons) is not list or not reasons or not all(type(r) is str and r for r in reasons)
                or "symbols" in report and type(symbols) is not list):
            return "schema", []
        if expected is None:
            return ("uncleared" if symbols else "protected"), []
        return ("unknown-partial" if symbols else "unknown"), []
    if report.get("complete") is not True or reasons != []:
        return "schema", []
    if expected is None:
        return "overclaim", []
    if type(symbols) is not list or len(symbols) != 1 or type(symbols[0]) is not dict:
        return "wrong-count", []
    symbol = symbols[0]
    bad = [k for k in _KEYS if (k in symbol) != (k in expected) or encode(symbol.get(k)) != encode(expected.get(k))]
    for field, which in (("reads", "isRead"), ("writes", "isWrite")):
        if type(symbol.get(field)) is not list or (label["selected"] in symbol[field]) != label[which]:
            bad.append(which)
    return ("mismatch" if bad else "exact"), bad


def score(questions, labels, predictions):
    _require(predictions.get("fact") in _FACTS and predictions.get("inputs") == digest(questions),
             "unexpected fact or inputs")
    stats = inventory(questions, labels)
    rows, totals, by_group, by_role = [], Counter(), defaultdict(Counter), defaultdict(Counter)
    bad_fields, families, unstable = Counter(), defaultdict(list), 0
    for y, row in zip(labels, predictions["rows"], strict=True):
        _require(y["key"] == row["key"], "mismatched answer")
        status, bad = _grade(y, row)
        same = row.get("same") is True
        unstable += not same
        totals[status] += 1
        by_group[y["key"].split("/")[0]][status] += 1
        by_role[y["role"]][status] += 1
        bad_fields.update(bad)
        families[y["key"].rsplit("/", 1)[0]].append(same and status in {"exact", "protected"})
        rows.append(dict(key=y["key"], grade=status, mismatch=bad, same=same))
    return dict(inventory=stats, fact=predictions["fact"], totals=totals, byGroup=by_group, byRole=by_role,
                mismatches=bad_fields, completeFamilies=sum(all(v) for v in families.values()), unstable=unstable,
                rows=rows, rowsSha256=digest(rows), responses=digest(predictions))


def _write(path, result):
    with path.open("xb") as stream:
        stream.write(encode(result))


def main(generator=None):
    parser = argparse.ArgumentParser(description="Replay Java lexical observations")
    commands = parser.add_subparsers(dest="action", required=True)
    if generator:
        seal = commands.add_parser("freeze")
        seal.add_argument("directory", type=Path)
    ask = commands.add_parser("predict")
    ask.add_argument("inputs", type=Path)
    ask.add_argument("output", type=Path)
    ask.add_argument("--fact", required=True, choices=_FACTS)
    ask.add_argument("--reverse", action="store_true")
    ask.add_argument("--verify", type=Path)
    grade = commands.add_parser("score")
    for key in ("inputs", "labels", "responses", "output"):
        grade.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.action == "freeze":
        args.directory.mkdir()
        for name, (questions, labels) in generator().items():
            target = args.directory / name
            target.mkdir()
            _write(target / "inputs.json", questions)
            _write(target / "labels.json", labels)
            count = inventory(questions, labels)
            _write(target / "inventory.json", count)
            print(json.dumps({name: count}, sort_keys=True))
        return
    questions = json.loads(args.inputs.read_bytes())
    if args.action == "predict":
        times = {}
        response = predict(questions, args.fact, reverse=args.reverse, times=times)
        _write(args.output, response)
        print(json.dumps(dict(sha256=digest(response), times=times), sort_keys=True))
        if args.verify:
            _require(args.output.read_bytes() == args.verify.read_bytes(), "answers differ")
    else:
        report = score(questions, json.loads(args.labels.read_bytes()), json.loads(args.responses.read_bytes()))
        _write(args.output, report)
        print(json.dumps({k: v for k, v in report.items() if k != "rows"}, sort_keys=True))


if __name__ == "__main__":
    main(freeze)
