"""Small integer products with exact extrema for functions affine in each variable."""
from dataclasses import dataclass
from itertools import product
from math import prod

from .argument_bounds import _MAX, _Projection
from .decision_errors import Exhausted, Unsupported


@dataclass(slots=True)
class _Polynomial:
    # A frozenset identifies one square-free monomial by its distinct sources.
    model: _Projection
    origin: int
    coefficients: dict[frozenset[int],int]
    _range: tuple[int,int] | None = None

    def scaled(self,n):
        if n==1:
            return self
        return _Polynomial(self.model,self.origin*n,{k:v*n for k,v in self.coefficients.items()} if n else {})

    def variables(self):
        return frozenset().union(*self.coefficients)

    def combine(self,op,other):
        if op=="*":
            if not self.coefficients:
                return other.scaled(self.origin)
            if not other.coefficients:
                return self.scaled(other.origin)
            if self.variables() & other.variables():
                raise Unsupported("overlapping variable factors require a different integer domain")
            self.model.spend(len(self.coefficients)*len(other.coefficients))
            # Neither side contains the other's variables. The product of
            # two nonconstant monomials therefore has a unique factorization.
            terms = {a|b:x*y for a,x in self.coefficients.items() for b,y in other.coefficients.items()}
            if self.origin:
                terms.update({k:self.origin*v for k,v in other.coefficients.items()})
            if other.origin:
                terms.update({k:other.origin*v for k,v in self.coefficients.items()})
            return _Polynomial(self.model,self.origin*other.origin,terms)
        if op not in ("+","-"):
            raise Unsupported("expected addition, subtraction or disjoint integer products")
        sign = 1 if op=="+" else -1
        terms = self.coefficients.copy()
        for k,v in other.coefficients.items():
            terms[k] = terms.get(k,0) + sign*v
            if not terms[k]:
                del terms[k]
        return _Polynomial(self.model,self.origin+sign*other.origin,terms)

    def extrema(self):
        if self._range is not None:
            return self._range
        a,b = self.model.parameter
        terms = self.coefficients
        lo = hi = self.origin
        # Singleton terms can be separated from the rest if their variable
        # appears nowhere else. Large purely affine comparisons stay cheap.
        coupled = frozenset().union(*(k for k in terms if len(k)>1))
        if len(coupled)>6:
            raise Exhausted("multiaffine vertex limit exceeded")
        rest = []
        for k,value in terms.items():
            if k & coupled:
                rest.append((k,value))
            else:
                lo += min(a*value,b*value)
                hi += max(a*value,b*value)
        if rest:
            # Fixing all but one coordinate gives an affine function. Each
            # extremum can move to an endpoint, one coordinate at a time.
            self.model.spend((1<<len(coupled))*sum(len(k)+1 for k,_ in rest))
            variables = sorted(coupled)
            values = []
            for corner in product((a,b),repeat=len(coupled)):
                point = dict(zip(variables,corner,strict=True))
                values.append(sum(c*prod(point[k] for k in keys) for keys,c in rest))
            lo += min(values)
            hi += max(values)
        self._range = lo,hi
        return self._range

    def endpoints(self,parameter):
        lo,hi = self.extrema()
        if lo < -_MAX or hi > _MAX:
            raise Unsupported("intermediate outside the small integer model")
        return lo,hi


class Projection(_Projection):
    def leaf(self,value,index=None):
        return _Polynomial(self,value,{} if index is None else {frozenset((index,)):1})


def margin(projection,row,terms):
    # The comparison itself is mathematical, unlike the bounded source operands.
    residual = projection.leaf(row[-1])
    for weight,term in zip(row[:-1],terms,strict=True):
        if weight:
            projection.spend(1+len(term.coefficients)+len(residual.coefficients))
            residual = residual.combine("+",term.scaled(weight))
    return residual.extrema()[0]
