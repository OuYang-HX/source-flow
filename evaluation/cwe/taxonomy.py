"""Read metadata from the pinned MITRE CWE catalog offline."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

CATALOG_VERSION = "5.1"
CATALOG_SHA256 = "e04ddb2205652ad60d85116333e20b88f136229b9207b34b6b43dcff15257a56"
_MEMBER = f"cwec_v{CATALOG_VERSION}.xml"
CATALOG_URL = f"https://cwe.mitre.org/data/xml/{_MEMBER}.zip"
_NS = {"": "http://cwe.mitre.org/cwe-8"}
_STATIC = {"Automated Static Analysis", "Automated Static Analysis - Source Code"}
_BINARY = "Automated Static Analysis - Binary or Bytecode"


@dataclass(frozen=True)
class Entry:
    """One Weakness, including deprecated records.

    Software and hardware indicate membership in views 699 and 1194.
    Static analysis covers generic or source-code methods, with binary
    methods tracked separately. Neither flag establishes AST suitability.
    Parents are direct ChildOf targets in Research Concepts (view 1000).
    """

    cwe: int
    status: str
    abstraction: str
    structure: str
    software: bool
    hardware: bool
    static_analysis: bool
    parents: tuple[int, ...]
    name: str = field(repr=False)
    binary_static_analysis: bool = False
    language_names: tuple[str, ...] = ()
    language_classes: tuple[str, ...] = ()

    @property
    def language_independent(self) -> bool:
        # This class and concrete language names are allowed to coexist.
        return "Not Language-Specific" in self.language_classes


def _index(root: ET.Element, path: str) -> dict[int, ET.Element]:
    nodes = {}
    for node in root.findall(path, _NS):
        number = int(node.attrib["ID"])
        if number in nodes:
            raise ValueError(f"duplicate CWE-{number} in {path}")
        nodes[number] = node
    return nodes


def _members(view: ET.Element, groups: dict[int, ET.Element], weaknesses: dict[int, ET.Element]) -> set[int]:
    # Follow only the view's own edges. Other views can reuse a grouping,
    # and a weakness can appear under several groupings.
    view_id = view.attrib["ID"]
    pending = list(view.findall("Members/Has_Member", _NS))
    seen = set()
    while pending:
        edge = pending.pop()
        if edge.attrib["View_ID"] != view_id:
            continue
        target = int(edge.attrib["CWE_ID"])
        if target in seen:
            continue
        seen.add(target)
        if target in groups:
            pending.extend(groups[target].findall("Relationships/Has_Member", _NS))
        elif target not in weaknesses:
            raise ValueError(f"unknown member CWE-{target} in view {view_id}")
    return seen & weaknesses.keys()


def _entries(root: ET.Element) -> dict[int, Entry]:
    if root.tag != f"{{{_NS['']}}}Weakness_Catalog" or root.get("Version") != CATALOG_VERSION:
        raise ValueError(f"expected MITRE CWE {CATALOG_VERSION} catalog with cwe-8 schema")
    weaknesses = _index(root, "Weaknesses/Weakness")
    groups = _index(root, "Groupings/Grouping")
    views = _index(root, "Views/View")
    software = _members(views[699], groups, weaknesses)
    hardware = _members(views[1194], groups, weaknesses)
    if not software or not hardware:
        raise ValueError("missing members of CWE view 699 or 1194")

    result = {}
    for number, node in sorted(weaknesses.items()):
        methods = {
            method.text for method in node.findall("Detection_Methods/Detection_Method/Method", _NS)
        }
        parents = {
            int(edge.attrib["CWE_ID"])
            for edge in node.findall("Related_Weaknesses/Related_Weakness", _NS)
            if edge.get("Nature") == "ChildOf" and edge.get("View_ID") == "1000"
        }
        if not parents <= weaknesses.keys():
            raise ValueError(f"unknown parent of CWE-{number} in view 1000")
        languages = node.findall("Applicable_Platforms/Language", _NS)
        result[number] = Entry(
            cwe=number,
            status=node.attrib["Status"],
            abstraction=node.attrib["Abstraction"],
            structure=node.attrib["Structure"],
            software=number in software,
            hardware=number in hardware,
            static_analysis=bool(methods & _STATIC),
            parents=tuple(sorted(parents)),
            name=node.attrib["Name"],
            binary_static_analysis=_BINARY in methods,
            language_names=tuple(sorted({v.attrib["Name"] for v in languages if "Name" in v.attrib})),
            language_classes=tuple(sorted({v.attrib["Class"] for v in languages if "Class" in v.attrib})),
        )
    return result


def load_catalog(path: Path) -> dict[int, Entry]:
    """Verify the exact ZIP before parsing. No download or extraction to disk."""
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != CATALOG_SHA256:
        raise ValueError(
            f"CWE {CATALOG_VERSION} ZIP SHA-256 mismatch, expected {CATALOG_SHA256} from {CATALOG_URL}"
        )
    try:
        with ZipFile(BytesIO(raw)) as archive:
            if archive.namelist() != [_MEMBER]:
                raise ValueError(f"expected a single {_MEMBER} in CWE {CATALOG_VERSION} ZIP")
            return _entries(ET.fromstring(archive.read(_MEMBER)))
    except (BadZipFile, ET.ParseError, KeyError) as exc:
        raise ValueError(f"invalid CWE {CATALOG_VERSION} catalog from {CATALOG_URL}: {exc}") from exc
