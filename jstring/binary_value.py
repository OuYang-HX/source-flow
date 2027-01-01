"""Exact, bounded rational arithmetic and nearest-even binary storage."""
from fractions import Fraction
import operator
import re

from .decision_errors import Exhausted, Unsupported

# Precision, smallest subnormal exponent and maximum normal exponent.
_FORMAT = {32:(24,-149,127),64:(53,-1074,1023)}
_OP = {"+":operator.add,"-":operator.sub,"*":operator.mul,"/":operator.truediv}
TEXT = re.compile(r"(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)(?:[eE]([+-]?[0-9]{1,4}))?")


def bounded(value):
    if max(value.numerator.bit_length(),value.denominator.bit_length())>8192:
        raise Exhausted("rational width limit exceeded")
    return value


def decimal(token):
    if len(token)>1200:
        raise Exhausted("decimal width limit exceeded")
    match = TEXT.fullmatch(token)
    if not match:
        raise Unsupported("unsupported decimal token")
    if abs(int(match[1] or 0))>1200:
        raise Exhausted("decimal exponent limit exceeded")
    try:
        return bounded(Fraction(token))
    except ValueError:
        raise Exhausted("decimal conversion limit exceeded") from None


def rounded(value,bits):
    """Map a rational to an exact finite value. Both zero signs compare equally."""
    precision,least,highest = _FORMAT[bits]
    numerator,denominator = bounded(value).as_integer_ratio()
    if not numerator:
        return Fraction(0)
    n = abs(numerator)
    d = denominator
    order = n.bit_length()-d.bit_length()
    if n << max(-order,0) < d << max(order,0):
        order -= 1
    # Quantize in integer units of one ulp. At the bottom the quantum
    # stops decreasing, so underflow and the normal boundary need no cast.
    unit = max(order-precision+1,least)
    d <<= max(unit,0)
    q,r = divmod(n << max(-unit,0),d)
    if 2*r>d or 2*r==d and q%2:
        q += 1
    if q.bit_length()-1+unit>highest:
        raise Unsupported("non-finite rounded value")
    signed = -q if numerator<0 else q
    return Fraction(signed << max(unit,0),1 << max(-unit,0))


def apply(op,left,right):
    if op=="/" and not right:
        raise Unsupported("division by mathematical or rounded zero")
    return bounded(_OP[op](left,right))


def direction(difference):
    return int(difference>0)-int(difference<0)
