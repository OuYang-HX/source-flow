"""A small shared spelling for transporting ordinary text through quoted source."""
from .decision_errors import Unsupported


def decode(raw,lang):
    def reject():
        raise Unsupported("unsupported common text escape")

    if len(raw)<2 or raw[0]!='"' or raw[-1]!='"':
        reject()
    simple = {'"':'"', "\\":"\\", "n":"\n", "t":"\t", "r":"\r"}
    if lang!="rust":
        simple.update(b="\b",f="\f")
    out = []
    i = 1
    while i<len(raw)-1:
        ch = raw[i]
        i += 1
        if ch in ('"',"\r","\n","\0"):
            reject()
        if ch=="\\":
            if i>=len(raw)-1:
                reject()
            token = raw[i]
            i += 1
            if token=="u" and lang in ("javascript","typescript","tsx","arkts","python","go"):
                digits = raw[i:i+4]
                if len(digits)!=4 or any(c not in "0123456789abcdefABCDEF" for c in digits):
                    reject()
                cp = int(digits,16)
                if 0xd800<=cp<=0xdfff:
                    reject()
                ch = chr(cp)
                i += 4
            elif token in simple:
                ch = simple[token]
            else:
                reject()
        out.append(ch)
    return "".join(out)
