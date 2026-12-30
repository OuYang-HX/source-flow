"""Primitive Java tokens used as type evidence, never executed (JLS 3.10)."""
from __future__ import annotations

import re

from .direct_calls import _require

_ESCAPES = dict(zip("btnfrs\"'\\", "\b\t\n\f\r \"'\\", strict=True))


def character(node):
    """A Java char contains exactly one UTF-16 code unit."""
    _require(node.end_byte-node.start_byte <= 80 and not node.has_error, "unsupported character literal")
    raw = node.text.decode()
    _require(len(raw)>=3 and raw[0]==raw[-1]=="'", "expected single quotes")
    inner = raw[1:-1]
    if len(inner)==2 and inner[0]=="\\" and inner[1] in _ESCAPES:
        return ord(_ESCAPES[inner[1]])
    if re.fullmatch(r"\\(?:[0-7]{1,2}|[0-3][0-7]{2})",inner):
        return int(inner[1:],8)
    if re.fullmatch(r"\\u+[0-9a-fA-F]{4}",inner):
        # Escapes are translated before tokenization. Do not accept a
        # translated quote, line terminator or escape introducer here.
        inner = chr(int(inner[-4:],16))
    _require(len(inner)==1 and ord(inner)<=65535 and inner not in "'\\\r\n",
             "expected one character code unit")
    return ord(inner)


def _binary(significand, denominator, precision, upper):
    """Round once, ties to even. Return an integer significand and a binary scale."""
    if not significand:
        return 0,0
    exponent = significand.bit_length()-denominator.bit_length()
    if (significand << max(0,-exponent)) < (denominator << max(0,exponent)):
        exponent -= 1
    _require(exponent<=upper and exponent>=1-upper-precision, "floating literal out of range")
    scale = max(exponent,1-upper) - (precision-1)
    numer = significand << max(0,-scale)
    denom = denominator << max(0,scale)
    units, remainder = divmod(numer,denom)
    if 2*remainder>denom or 2*remainder==denom and units&1:
        units += 1
    _require(units and units.bit_length()-1+scale<=upper, "floating literal out of range")
    return units,scale


def floating(node):
    """A token's target type and exact rounded magnitude. The sign is a separate operator."""
    _require(node.end_byte-node.start_byte<=160 and not node.has_error,"excessive floating literal")
    raw = node.text.decode().replace("_","").lower()
    token = "float" if raw.endswith("f") else "double"
    if raw.endswith(("f","d")):
        raw = raw[:-1]
    hexa = node.type=="hex_floating_point_literal"
    mantissa, marker, power = raw.partition("p" if hexa else "e")
    _require((not hexa or mantissa.startswith("0x") and marker)
             and (not marker or re.fullmatch("[+-]?[0-9]+", power)), "invalid floating token")
    if hexa:
        mantissa = mantissa[2:]
    whole, _, fraction = mantissa.partition(".")
    digits = whole+fraction
    _require(re.fullmatch("[0-9a-f]+" if hexa else "[0-9]+",digits), "invalid floating significand")
    number = int(digits,16 if hexa else 10)
    if not number:
        return token,0,0
    exponent = (int(power) if marker else 0) - len(fraction)*(4 if hexa else 1)
    _require(abs(exponent)<=2048, "excessive floating exponent")
    radix = 2 if hexa else 10
    number *= radix**max(exponent,0)
    denominator = radix**max(-exponent,0)
    precision,upper = (24,127) if token=="float" else (53,1023)
    return token,*_binary(number,denominator,precision,upper)


def floating_cast(node, dest, query, depth):
    """Direct floating token (possibly signed or grouped) to Java integral storage."""
    negative = False
    while node.type in {"parenthesized_expression","unary_expression"}:
        query._step(depth)
        depth += 1
        _require(node.child_count<=16,"excessive floating cast")
        items = [c for c in node.children if not c.is_extra]
        if node.type=="unary_expression" and len(items)==2 and items[0].type in {"+","-"}:
            negative ^= items[0].type=="-"
        elif node.type!="parenthesized_expression" or len(items)!=3:
            return None
        node = items[1]
    if node.type not in {"decimal_floating_point_literal","hex_floating_point_literal"}:
        return None
    query._step(depth)
    _,units,scale = floating(node)
    magnitude = (units<<scale) if scale>=0 else (units>>-scale)
    # JLS 5.1.3 uses a saturated int or long before any further narrowing.
    boundary = 1 << (63 if dest=="long" else 31)
    return min(boundary-1,max(-boundary,-magnitude if negative else magnitude))
