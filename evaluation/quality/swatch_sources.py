"""Bounded metadata from the fixed SARD 111 assertion classroom only.

Only exact files inside the verified teaching archive are consulted. Use
declared names and package paths, never solution labels, suggested answers,
file-number conventions or particular names of library fields.
"""
from collections import defaultdict
from hashlib import sha256
from pathlib import PurePosixPath
from zipfile import ZipFile

from tree_sitter import Parser

from jstring.languages import grammar
from . import lesson_probe
from .replay import _check


def _header(raw):
    c = Parser(grammar("java")).parse(raw).root_node
    if c.has_error or c.descendant_count > 4096 or len(raw) > 65536:
        return None
    children = [t for t in c.named_children if not t.is_extra]
    classes = [t for t in children if t.type == "class_declaration"]
    if len(classes) != 1:
        return None
    owner = classes[0]
    name = owner.child_by_field_name("name")
    scopes = {""}
    imports = {}
    for t in children:
        parts = [k for k in t.named_children if not k.is_extra]
        if t.type == "package_declaration":
            scopes = {parts[0].text.decode()}
        if t.type == "import_declaration" and parts:
            path = parts[0].text.decode()
            if len(parts) > 1 and parts[1].type == "asterisk":
                scopes.add(path)
            else:
                package, _, simple = path.rpartition(".")
                imports[simple] = package
    base = owner.child_by_field_name("superclass")
    if base:
        names = [n for n in base.named_children if not n.is_extra]
        if len(names) != 1 or names[0].type != "type_identifier":
            return None
        base = names[0].text.decode()
    return dict(name=name.text.decode(), start=name.start_byte, end=name.end_byte, base=base,
                scopes=scopes, imports=imports, owner=owner)


def _receivers(owner):
    stack, names = [owner], set()
    while stack:
        node = stack.pop()
        if node.type == "field_access":
            obj = node.child_by_field_name("object")
            if obj and obj.type == "identifier":
                names.add(obj.text.decode())
        stack.extend(node.named_children)
    return sorted(names)


def _choose(header, index, load):
    def source(cls, name):
        packages = {cls["imports"][name]} if name in cls["imports"] else cls["scopes"]
        matches = [file for package in packages
                   for file in index.get((package, name), [])]
        if len(matches) != 1:
            return None
        file, = matches
        unit, raw = load(file)
        if not unit or unit["name"] != name:
            return None
        return (dict(file=file, source=raw.decode(), start=unit["start"], end=unit["end"]), unit)

    providers, parents = [], []
    if header is not None:
        for name in _receivers(header["owner"]):
            if name != header["name"] and (item := source(header, name)):
                providers.append(item[0])
    if not 1 <= len(providers) <= 4:
        return [], []
    current = header
    used = {header["name"]}
    while current["base"]:
        name = current["base"]
        if name in used or len(parents) >= 4 or not (item := source(current, name)):
            return [], []
        used.add(name)
        parent, current = item
        parents.append(parent)
    return providers, parents


def sources(archive):
    raw = lesson_probe.sources(archive)  # also verifies the pinned archive digest
    index, cache = defaultdict(list), {}
    with ZipFile(archive) as data:
        for name in data.namelist():
            parts = PurePosixPath(name).parts
            if "src" not in parts or not name.endswith(".java"):
                continue
            i = parts.index("src")
            index[(".".join(parts[i+1:-1]), parts[-1][:-5])].append(name)

        def load(file):
            if file not in cache:
                item = data.getinfo(file)
                _check(item.file_size <= 65536, "classroom dependency size changed")
                text = data.read(item)
                cache[file] = _header(text), text
            return cache[file]

        result = {}
        for k, text in raw.items():
            providers, parents = _choose(_header(text), index, load)
            result[k] = dict(source=text.decode(), providers=providers, parents=parents)
        return result


def manifest(rows):
    def anchor(item):
        return {**{k: item[k] for k in ("file", "start", "end")},
                "sha256": sha256(item["source"].encode()).hexdigest()}
    return {key: {k: [anchor(v) for v in row[k]] for k in ("providers", "parents")}
            for key, row in rows.items()}
