"""Hand-labelled Python source. Never import, compile or run a fixture."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass
from textwrap import indent
from time import perf_counter_ns


@dataclass(frozen=True)
class Sample:
    name: str
    source: str
    span: tuple[int, int]
    expected: str
    standard_module: bool = False


# § immediately precedes the selected token. SLOT is varied without changing
# the label. Each tuple is labelled by hand, before consulting an analyser.
FUNCTIONS = {
    "assigned": [
        ("positional", "SLOT", "return §SLOT"),
        ("keyword_only", "*, SLOT=2", "return §SLOT"),
        ("annotated", "SLOT: int = 3", "return §SLOT"),
        ("varargs", "*SLOT", "return §SLOT"),
        ("kwargs", "**SLOT", "return §SLOT"),
        ("ordinary", "", "SLOT = 4\nreturn §SLOT"),
        ("parameter_before_write", "SLOT", "SLOT = §SLOT + 1\nreturn SLOT"),
        ("rebind", "SLOT", "del SLOT\nSLOT = 7\nreturn §SLOT"),
        ("destructure", "sizes", "SLOT, gap = sizes\nreturn §SLOT"),
        ("both_arms", "flag", "if flag:\n    SLOT = 2\nelse:\n    SLOT = 4\nreturn §SLOT"),
        ("early_exit", "flag", "if flag:\n    return 0\nelse:\n    SLOT = 2\nreturn §SLOT"),
        ("import_head", "", "import SLOT.helpers\nreturn §SLOT"),
        ("import_alias", "", "import layout.units as SLOT\nreturn §SLOT"),
        ("from_import", "", "from layout import SLOT\nreturn §SLOT"),
        ("from_alias", "", "from layout import width as SLOT\nreturn §SLOT"),
        ("for_body", "sizes", "for SLOT in sizes:\n    return §SLOT"),
        ("loop_prior", "SLOT, sizes", "for SLOT in sizes:\n    pass\nreturn §SLOT"),
        ("context_body", "panel", "with panel as SLOT:\n    return §SLOT"),
        ("context_exit", "panel", "with panel as SLOT:\n    pass\nreturn §SLOT"),
        ("exception_body", "panel", "try:\n    panel()\nexcept ValueError as SLOT:\n    return §SLOT"),
        ("nested_name", "", "def SLOT():\n    return 1\nreturn §SLOT"),
        ("outer_survives", "SLOT", "def chip(SLOT):\n    del SLOT\nreturn §SLOT"),
        ("inner_parameter", "", "def chip(SLOT):\n    return §SLOT\nSLOT = 1"),
        ("argument_value", "SLOT, paint", "return paint(SLOT=§SLOT)"),
    ],
    "missing": [
        ("later_store", "", "width = §SLOT\nSLOT = 4\nreturn width"),
        ("unreachable_store", "", "return §SLOT\nSLOT = 2"),
        ("self_rhs", "", "SLOT = §SLOT + 1"),
        ("augmented", "", "§SLOT += 1"),
        ("annotation_only", "", "SLOT: int\nreturn §SLOT"),
        ("deleted_parameter", "SLOT", "del SLOT\nreturn §SLOT"),
        ("future_delete", "", "width = §SLOT\ndel SLOT"),
        ("later_import", "", "width = §SLOT\nimport layout as SLOT"),
        ("later_from", "", "width = §SLOT\nfrom layout import SLOT"),
        ("iterable_first", "", "for SLOT in §SLOT:\n    pass"),
        ("context_first", "", "with §SLOT as SLOT:\n    pass"),
        ("exception_cleanup", "panel", "try:\n    panel()\nexcept ValueError as SLOT:\n    pass\nreturn §SLOT"),
        ("before_handler", "panel", "width = §SLOT\ntry:\n    panel()\nexcept ValueError as SLOT:\n    pass"),
        ("inner_shadow", "SLOT", "def chip():\n    width = §SLOT\n    SLOT = 4\n    return width"),
        ("nested_not_outer", "", "def chip():\n    SLOT = 3\nwidth = §SLOT\nSLOT = 5"),
        ("nested_def_later", "", "width = §SLOT\ndef SLOT():\n    return 2"),
        ("untaken_store", "", "if False:\n    SLOT = 3\nreturn §SLOT"),
    ],
    "mixed": [
        ("partial", "flag", "if flag:\n    SLOT = 2\nreturn §SLOT"),
        ("partial_delete", "SLOT, flag", "if flag:\n    del SLOT\nreturn §SLOT"),
        ("partial_import", "flag", "if flag:\n    import layout as SLOT\nreturn §SLOT"),
        ("loop_exit", "sizes", "for SLOT in sizes:\n    pass\nreturn §SLOT"),
        ("handler_clears", "SLOT, panel", "try:\n    panel()\nexcept ValueError as SLOT:\n    pass\nreturn §SLOT"),
    ],
    "unknown": [
        ("free", "", "return §SLOT"),
        ("free_in_inner", "SLOT", "def chip():\n    return §SLOT"),
        ("global", "", "global SLOT\nreturn §SLOT\nSLOT = 1"),
        ("nonlocal", "SLOT", "def chip():\n    nonlocal SLOT\n    return §SLOT"),
        ("captured_write", "SLOT", "def chip():\n    nonlocal SLOT\n    del SLOT\nchip()\nreturn §SLOT"),
        ("parameter_token", "§SLOT", "return SLOT"),
        ("write_token", "", "§SLOT = 2"),
        ("delete_token", "SLOT", "del §SLOT"),
        ("attribute_name", "SLOT, panel", "return panel.§SLOT"),
        ("keyword_name", "SLOT, paint", "return paint(§SLOT=4)"),
        ("import_token", "", "import layout as §SLOT"),
        ("comprehension", "sizes", "return [§SLOT for SLOT in sizes]"),
        ("lambda", "SLOT", "return lambda: §SLOT"),
        ("dead_read", "SLOT", "return 1\nreturn §SLOT"),
        ("cleanup", "panel", "try:\n    SLOT = panel()\nfinally:\n    width = §SLOT"),
        ("partial_handler", "panel", "try:\n    SLOT = panel()\nexcept ValueError:\n    return §SLOT"),
        ("dynamic", "code", "exec(code)\nwidth = §SLOT\nSLOT = 1"),
        ("context_suppression", "panel", "with panel:\n    SLOT = panel()\nreturn §SLOT"),
    ],
}


def _sample(name, source, expected, symbol, standard=False):
    prefix, rest = ("# 布局\n" + source + "\n").replace("SLOT", symbol).split("§")
    if not rest.startswith(symbol):
        raise ValueError(name)
    start = len(prefix.encode())
    return Sample(name, prefix + rest, (start, start + len(symbol.encode())), expected, standard)


def corpus():
    result = []
    for symbol in ("inset", "_size7", "栏宽"):
        for expected, rows in FUNCTIONS.items():
            for name, params, body in rows:
                text = f"def layout({params}):\n" + indent(body, "    ")
                result.append(_sample(name, text, expected, symbol))
        for name, source, ordinary, explicit in [
            ("module_store", "SLOT = 2\nwidth = §SLOT", "assigned", "assigned"),
            ("module_late", "width = §SLOT\nSLOT = 2", "unknown", "missing"),
            ("module_deleted", "SLOT = 2\ndel SLOT\nwidth = §SLOT", "unknown", "missing"),
            ("module_import", "import layout as SLOT\nwidth = §SLOT", "assigned", "assigned"),
            ("module_free", "width = §SLOT", "unknown", "unknown"),
            ("module_dynamic", "setup()\nwidth = §SLOT\nSLOT = 2", "unknown", "unknown"),
            ("module_star", "from layout import *\nwidth = §SLOT\nSLOT = 2", "unknown", "unknown"),
            ("class_body", "class Row:\n    width = §SLOT\n    SLOT = 2", "unknown", "unknown"),
            ("invalid_jump", "def layout(SLOT):\n    break\n    return §SLOT", "unknown", "unknown"),
        ]:
            for standard, expected in ((False, ordinary), (True, explicit)):
                result.append(_sample(name, source, expected, symbol, standard))
    result.extend([
        _sample("builtin_fallback", "width = §SLOT\nSLOT = 1", "unknown", "len", True),
        _sample("builtin_shadow", "def layout():\n    width = §SLOT\n    SLOT = 1", "missing", "len"),
        _sample("module_metadata", "width = §SLOT\nSLOT = 2", "unknown", "__name__", True),
        _sample("normalized", "def layout():\n    K = 2\n    return §SLOT", "assigned", "K"),
    ])
    return result


def fingerprint(samples):
    payload = json.dumps([asdict(s) for s in samples], separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def evaluate():
    from tree_sitter import Language, Parser
    import tree_sitter_python
    from jstring.py_bindings import PythonBindings

    parser = Parser(Language(tree_sitter_python.language()))
    samples = corpus()
    counts, by_expected, rows = Counter(), {key: Counter() for key in FUNCTIONS}, []
    cold = warm = 0
    for sample in samples:
        tree = parser.parse(sample.source.encode())
        node = tree.root_node.descendant_for_byte_range(*sample.span)
        if tree.root_node.has_error or node.type != "identifier" or node.byte_range != sample.span:
            raise ValueError(sample.name)
        start = perf_counter_ns()
        query = PythonBindings("Page.py", tree.root_node, standard_module=sample.standard_module)
        answer = query.describe(node)
        middle = perf_counter_ns()
        replay = query.describe(node)
        end = perf_counter_ns()
        cold += middle - start
        warm += end - middle
        status = answer["status"]
        if (answer != replay or status not in FUNCTIONS or answer["complete"] != (status != "unknown")
                or bool(answer["reasons"]) != (status == "unknown")
                or answer["byteOffset"] != dict(zip(("start", "end"), sample.span))):
            raise ValueError(sample.name)
        if sample.expected == "unknown":
            outcome = "abstained" if status == "unknown" else "unsupportedClaim"
        else:
            outcome = "unknown" if status == "unknown" else "correct" if status == sample.expected else "wrong"
        counts[outcome] += 1
        by_expected[sample.expected][status] += 1
        rows.append({"name": sample.name, "expected": sample.expected, "status": status,
                     "standardModule": sample.standard_module, "reasons": answer["reasons"]})
    return {"sha256": fingerprint(samples), "count": len(samples), "scores": counts,
            "byExpected": by_expected, "queries": rows, "firstMs": cold / 1e6, "repeatMs": warm / 1e6}


if __name__ == "__main__":
    print(json.dumps(evaluate(), sort_keys=True, indent=2))
