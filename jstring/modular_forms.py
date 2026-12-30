"""Small, optional integer relations within a single Java query.

Terms are residues modulo the evaluation width. In particular, these are
not bounds in mathematical integers. A value known only modulo 2^32 cannot
be treated as an affine function of the same arguments modulo 2^64.
"""
from __future__ import annotations

from dataclasses import dataclass

from .domain import Datum, evidence, literal

_MAX_TERMS = 4


@dataclass(frozen=True, slots=True)
class _Linear(Datum):
    bits: int = 0
    constant: int = 0
    terms: tuple = ()


def _build(datum, bits, constant, terms):
    return _Linear(datum.kind, datum.values, datum.lower, datum.upper, datum.nullness,
                   datum.ref, datum.steps, bits, constant, terms)


def seed(flow, frame):
    # Unique symbols belong to the root invocation. A nested invocation
    # may propagate them, but must never synthesize a fresh local symbol
    # using the same declaration as a previous invocation.
    if not flow.capture or len(flow.ir.params) > 16:
        return
    for node in flow.ir.params:
        token = flow.storage[node]
        item = frame.env.get(node)
        if (token in {"byte","short","char","int","long"} and item
                and item.kind == "integer" and not item.exact):
            # The input symbol denotes the original signed (or char)
            # value, also when widened. Only an operation loses high bits.
            frame.env[node] = _build(item, 64, 0, ((node,1),))


def _parts(value,bits):
    if value.exact and value.kind == "integer":
        return value.values[0], ()
    if isinstance(value,_Linear) and value.bits >= bits:
        return value.constant, value.terms
    return None


def arithmetic(op, a, b, bits, result, budget):
    if (result.kind != "integer" or result.exact or bits not in (32,64)
            or not (isinstance(a,_Linear) or isinstance(b,_Linear))):
        return result
    x, y = _parts(a,bits), _parts(b,bits)
    if x is None or y is None or op=="*" and x[1] and y[1]:
        return result
    budget.spend(1+len(x[1])+len(y[1]))
    if op == "*":
        constant = x[0]*y[0]
        terms = {k:v*y[0] for k,v in x[1]} | {k:v*x[0] for k,v in y[1]}
    else:
        sign = 1 if op == "+" else -1
        constant = x[0]+sign*y[0]
        terms = dict(x[1])
        for key, coefficient in y[1]:
            terms[key] = terms.get(key,0)+sign*coefficient
    mod = 1 << bits
    constant = (constant + mod//2) % mod - mod//2
    items = [(key,n%mod) for key,n in terms.items() if n%mod]
    if not items:
        return literal(constant).via(evidence(a.steps,b.steps))
    if len(items) > _MAX_TERMS:
        return result
    return _build(result,bits,constant,tuple(sorted(items,key=lambda item:item[0].start_byte)))
