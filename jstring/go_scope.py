"""Common package identity across explicitly supplied Go snapshots.

Inputs can use either separator regardless of the host. Paths are lexical,
case sensitive and resolved only against other supplied keys.
"""
from __future__ import annotations

from posixpath import dirname, normpath


def directory(file):
    return dirname(normpath(file.replace("\\", "/")))


def package_of(nodes):
    if not nodes or nodes[0].type != "package_clause" or any(n.type == "package_clause" for n in nodes[1:]):
        return None
    return package_name(nodes[0])


def package_name(clause):
    """Go comments are extra nodes, including between a keyword and a name."""
    if not clause or clause.type != "package_clause" or clause.has_error or clause.child_count > 128:
        return None
    names = [n for n in clause.named_children if not n.is_extra]
    if len(names) != 1 or names[0].type != "package_identifier":
        return None
    name = names[0]
    if name.is_missing or not 0 < name.end_byte - name.start_byte <= 256 or name.text == b"_":
        return None
    return name.text
