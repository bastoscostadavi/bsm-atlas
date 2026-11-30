"""Bounded exact refutations of a scalar charge's zero locus.

Only affine equalities, polynomial substitution and linear inequalities are
used. A proof of inconsistency is sufficient; unknown cases return False.
This is not a general parameter-domain satisfiability solver.
"""
from fractions import Fraction
from math import gcd
from functools import reduce

LIMIT = 256


def _affine(terms, count):
    row = [Fraction(0)] * (count + 1)
    for powers, value in terms.items():
        if sum(powers) == 0:
            row[-1] += value
        elif sum(powers) == 1:
            row[powers.index(1)] += value
        else:
            return None
    return row


def _rref(rows, count):
    rows = [list(row) for row in rows]
    pivots, position = [], 0
    for column in range(count):
        found = next((i for i in range(position, len(rows)) if rows[i][column]), None)
        if found is None:
            continue
        rows[position], rows[found] = rows[found], rows[position]
        divisor = rows[position][column]
        rows[position] = [value / divisor for value in rows[position]]
        for i in range(len(rows)):
            if i != position and rows[i][column]:
                multiplier = rows[i][column]
                rows[i] = [a - multiplier*b for a,b in zip(rows[i],rows[position])]
                if any(max(abs(v.numerator).bit_length(),v.denominator.bit_length())>4096 for v in rows[i]):
                    raise OverflowError('Bounded linear proof coefficient limit')
        pivots.append(column)
        position += 1
        if position == len(rows):
            break
    if any(not any(row[:-1]) and row[-1] for row in rows):
        return None
    return dict(zip(pivots, rows[:position]))


def _multiply(left, right):
    result = {}
    for a,x in left.items():
        for b,y in right.items():
            powers = tuple(i+j for i,j in zip(a,b))
            result[powers] = result.get(powers, 0) + x*y
    result = {key:value for key,value in result.items() if value}
    if len(result) > LIMIT or any(max(abs(v.numerator).bit_length(),v.denominator.bit_length())>4096 for v in result.values()):
        raise OverflowError('Bounded scalar-domain proof limit')
    return result


def _substitute(terms, rows, count):
    zero = (0,)*count
    substitutions = {}
    for i in range(count):
        if i in rows:
            row = rows[i]
            value = {zero:-row[-1]} if row[-1] else {}
            for j in range(count):
                if j != i and row[j]:
                    powers = tuple(int(k==j) for k in range(count))
                    value[powers] = -row[j]
        else:
            value = {tuple(int(k==i) for k in range(count)):Fraction(1)}
        substitutions[i] = value
    result = {}
    for powers, coefficient in terms.items():
        value = {zero:Fraction(coefficient)}
        for i, exponent in enumerate(powers):
            for _ in range(exponent):
                value = _multiply(value, substitutions[i])
        for key, coefficient in value.items():
            result[key] = result.get(key, 0) + coefficient
    return {key:value for key,value in result.items() if value}


def _difference(left, right):
    result = dict(left.terms)
    for powers, value in right.terms.items():
        result[powers] = result.get(powers,0)-value
    return {key:Fraction(value) for key,value in result.items() if value}


def _nonnegative(terms):
    return all(value>=0 and all(power%2==0 for power in powers) for powers,value in terms.items())


def _linear_inconsistent(inequalities, count):
    # Each row means sum(coeff*x)+constant >= 0, or > 0 if strict.
    rows = inequalities
    for column in range(count):
        positive, negative, neutral = [], [], []
        for row,strict in rows:
            if not any(row[:-1]) and (row[-1]<0 or (not row[-1] and strict)):
                return True
            target = positive if row[column]>0 else negative if row[column]<0 else neutral
            target.append((row,strict))
        if len(positive)*len(negative)+len(neutral)>LIMIT:
            return False
        rows = list(neutral)
        for a,sa in positive:
            for b,sb in negative:
                combined = [x/a[column]+y/(-b[column]) for x,y in zip(a,b)]
                if any(max(abs(v.numerator).bit_length(),v.denominator.bit_length())>4096 for v in combined):
                    return False
                rows.append((combined,sa or sb))
    return any(row[-1]<0 or (not row[-1] and strict) for row,strict in rows)


def excludes_zero(polynomial, atoms):
    """True only when exact necessary conditions refute charge==0."""
    return excludes_joint_zero([polynomial], atoms)


def excludes_joint_zero(polynomials, atoms):
    """Refute simultaneous charge zeros by exact affine substitution only.

    Each affine zero equation is necessary for the full charge vector to vanish.
    Ignoring non-affine zero equations only weakens the proof, so uncertainty
    returns False and can never certify a changing scalar count.
    """
    polynomials = list(polynomials)
    if not polynomials:
        return False
    names = polynomials[0].names
    if any(p.names != names for p in polynomials):
        return False
    count = len(names)
    equalities = []
    for polynomial in polynomials:
        affine = _affine(polynomial.terms, count)
        if affine is None:
            continue
        coefficients = [abs(int(v)) for v in affine[:-1] if v]
        if coefficients and int(affine[-1]) % reduce(gcd, coefficients):
            return True
        equalities.append(affine)
    if not equalities:
        return False
    for left,op,right,_ in atoms:
        if op=='==':
            row = _affine(_difference(left,right), count)
            if row is not None:
                equalities.append(row)
    try:
        rows = _rref(equalities,count)
    except OverflowError:
        return False
    if rows is None:
        return True
    inequalities = []
    try:
        for left,op,right,_ in atoms:
            terms = _substitute(_difference(left,right),rows,count)
            zero = (0,)*count
            if not terms or set(terms)<={zero}:
                value = terms.get(zero,0)
                valid = {'==':value==0,'!=':value!=0,'>':value>0,'>=':value>=0,'<':value<0,'<=':value<=0}[op]
                if not valid:
                    return True
                continue
            negative = {key:-value for key,value in terms.items()}
            if (op=='>' and _nonnegative(negative)) or (op=='<' and _nonnegative(terms)):
                return True
            row = _affine(terms,count)
            if row is not None and op in ('>','>=','<','<='):
                if op in ('<','<='):
                    row = [-value for value in row]
                inequalities.append((row,op in ('>','<')))
        return _linear_inconsistent(inequalities,count)
    except OverflowError:
        return False
