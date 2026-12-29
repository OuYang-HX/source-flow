"""Shared classroom exercises, instantiated separately for each grammar."""


def emit(add):
    """Add only explicit, language-specific variants."""
    from . import collections_lab, comment_contracts, constant_scope, context, counting, ecma
    from . import extra_classes, go_rust, idioms, java
    from . import local_logic, native, numeric, python, sql

    for pack in (collections_lab, ecma, extra_classes, go_rust, idioms, java, native, numeric,
                 python, sql, counting, local_logic, context, constant_scope, comment_contracts):
        pack.emit(add)
