"""Post-prediction template labels for Juliet Java 1.3 only."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterator

from tree_sitter import Node

from .suite import SuiteCase

_FILE = re.compile(
    r"(?P<base>(?P<stem>CWE[0-9]+_.*_)(?P<variant>0[1-9]|[1-7][0-9]|8[01]))"
    r"(?P<part>[a-z]?|_(?:bad|base|goodB2G|goodG2B|good[1-5]))\.java"
)
_METHOD = re.compile(r"(bad|good(?:[1-5]|(?:B2G|G2B)[12]?))(Sink|Source|_sink|_source)?")


def _filename(path: str) -> re.Match[str] | None:
    return _FILE.fullmatch(path.rsplit("/", 1)[-1])


def variant(case: SuiteCase) -> str:
    """Two-digit flow variant, or the empty string for unrecognized filenames."""
    match = _filename(case.files[0].path)
    return match["variant"] if match else ""


def family(case: SuiteCase) -> str:
    """Filename template between the double underscore and the flow suffix."""
    match = _filename(case.files[0].path)
    return match["stem"].partition("__")[2].removesuffix("_") if match else ""


def _methods(root: Node) -> Iterator[tuple[str, int]]:
    classes = [node for node in root.named_children if node.type == "class_declaration"]
    if root.has_error or len(classes) != 1:
        return
    for node in classes[0].child_by_field_name("body").named_children:
        if node.type == "method_declaration" and node.child_by_field_name("body") is not None:
            yield node.child_by_field_name("name").text.decode(), node.start_byte


def scenario_groups(
    case: SuiteCase, roots: tuple[Node, ...],
) -> dict[str, tuple[tuple[int, int], ...]]:
    """Map concrete entries to (manifest file index, declaration start byte) pairs.

    Resolve template names only after predictions are fixed. No annotation lines,
    prediction results, invocation tracing or inferred negative labels are used.
    """
    if len(case.files) != len(roots):
        raise ValueError("expected one Java root per Juliet member in manifest order")
    files = [_filename(file.path) for file in case.files]
    if not all(files) or len({file["base"] for file in files}) != 1:
        return {}
    # Separate *_01_bad.java and *_01_good1.java classes lack a canonical
    # method entry file. Do not assign labels from those filenames alone.
    if sum(file["part"] in ("", "a") for file in files) != 1:
        return {}

    entries = Counter()
    groups = defaultdict(list)
    for index, (file, root) in enumerate(zip(files, roots, strict=True)):
        part = file["part"]
        for name, start in _methods(root):
            if part.startswith("_"):
                # Variant 81 uses the same method name in different subclasses.
                if (file["variant"] == "81" and part in ("_bad", "_goodB2G", "_goodG2B")
                        and name == "action"):
                    groups[part[1:]].append((index, start))
                continue
            method = _METHOD.fullmatch(name)
            if method:
                key, helper = method.groups()
                if part in ("", "a") and not helper:
                    entries[key] += 1
                groups[key].append((index, start))
    return {key: tuple(groups[key]) for key, count in entries.items() if count == 1}
