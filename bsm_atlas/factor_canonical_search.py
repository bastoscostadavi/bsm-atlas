"""Bound the existing numerical identity minimum without changing its order."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from .entry_validation import IncompleteContent


@dataclass(frozen=True)
class _Row:
    direct: tuple
    dual: tuple
    orientation: dict
    charged: bool
    tail: int
    copies: str


def _encode_rows(fields):
    """Sort compressed JSON tokens exactly as their original strings sort."""
    tokens = {value for direct, dual, _, _, _, tail, _ in fields
              for value in (*direct, *dual, tail)}
    codes = {word: i for i, word in enumerate(sorted(tokens))}
    copies = Counter()
    representatives = {}
    for direct, dual, charges, comparisons, scalar, tail, count in fields:
        # The input already orients real modules in source order. Equality of
        # oriented rows is preserved by every permitted column/sign action.
        key = direct, tail
        copies[key] += count
        representatives[key] = dual, charges, comparisons, scalar
    rows = []
    for (direct, tail), count in copies.items():
        dual, charges, comparisons, scalar = representatives[direct, tail]
        orientation = charges or {i: -1 if flip else 1 for i, flip in comparisons.items()}
        rows.append(_Row(tuple(codes[x] for x in direct), tuple(codes[x] for x in dual),
                         orientation if scalar else {}, bool(charges), codes[tail],
                         str(count) + ','))
    return rows


def _sign_domains(fields, abelian, anchor):
    active = set().union(*(row[2] for row in fields))
    fixed = set(abelian - active)
    others = (abelian & active) - {anchor}
    if others and all(not (charges.keys() & others) or
                      (scalar and charges.keys() <= others and not comparisons)
                      for _, _, charges, comparisons, scalar, _, _ in fields):
        # Flipping these axes together either fixes a row or takes it to its
        # full scalar dual. Every row key and provenance coordinate survives.
        fixed.add(min(others))
    return {i: ((1,) if i in fixed else (-1, 1)) for i in abelian}


class _Search:
    def __init__(self, fields, groups, abelian, budget):
        self.rows = _encode_rows(fields)
        self.groups = groups
        self.positions = tuple(g for g, members in enumerate(groups) for _ in members)
        self.slots = tuple(tuple(i for i, g in enumerate(self.positions) if g == j)
                           for j in range(len(groups)))
        self.abelian = abelian
        self.budget = budget
        self.steps = 0
        self.best = None
        self.has_varied_copies = len({row.copies for row in self.rows}) > 1
        self.remaining = [set(group) for group in groups]
        self.order = [None] * len(self.positions)
        self.signs = [1] * len(self.positions)
        # Sparse charged scalar rows are constrained first by the last axes.
        # Several repeated simple-factor groups benefit from the opposite order.
        self.reverse = not abelian or not any(len(group) > 1 and group[0] not in abelian
                                             for group in groups)
        chiral_axes = set().union(*(charges for _, _, charges, _, scalar, _, _ in fields if not scalar))
        self.anchor = next(iter(chiral_axes)) if self.reverse and len(abelian) > 1 and len(chiral_axes) == 1 else None
        self.sign_domains = _sign_domains(fields, abelian, self.anchor)
        for i, group in enumerate(groups):
            if len(group) == 1 and group[0] not in abelian:
                self.order[self.slots[i][0]] = group[0]
                self.remaining[i].clear()

    def _orientations(self, row):
        if not row.orientation:
            return (True,)
        for position, column in enumerate(self.order):
            if column is None:
                if any(i in row.orientation for i in self.remaining[self.positions[position]]):
                    # The earliest distinguishing coordinate is still unknown.
                    return True, False
            elif column in row.orientation:
                return (row.orientation[column] * self.signs[position] > 0,)
        return (True,)

    def _interval(self, row, placed, open_groups):
        orientations = self._orientations(row)
        # The unfixed positions in this group form a prefix or suffix except
        # for the optional preassigned axis. If that axis is neutral in this
        # row, the first unresolved nonzero scalar charge must be positive.
        first_positive = (row.charged and len(orientations) == 2
                          and self.anchor not in row.orientation)
        low = high = None
        for direct in orientations:
            a, b = (row.direct, row.dual) if direct else (row.dual, row.direct)
            lower = [None] * len(self.order)
            upper = lower.copy() if self.has_varied_copies else None
            for j, i, sign in placed:
                lower[j] = (a if sign > 0 else b)[i]
                if upper is not None:
                    upper[j] = lower[j]
            for abelian, remaining, open_slots in open_groups:
                if abelian:
                    mins = sorted(min(a[i], b[i]) if len(self.sign_domains[i]) == 2 else a[i]
                                  for i in remaining)
                    if upper is not None:
                        maxs = sorted((max(a[i], b[i]) if len(self.sign_domains[i]) == 2 else a[i]
                                       for i in remaining), reverse=True)
                    if first_positive:
                        neutral = [a[i] for i in remaining if i not in row.orientation]
                        active = sorted((max(a[i], b[i]), min(a[i], b[i]))
                                        for i in remaining if i in row.orientation)
                        if active:
                            mins = neutral + [active[0][0]] + sorted(value for _, value in active[1:])
                else:
                    mins = sorted(a[i] for i in remaining)
                    if upper is not None:
                        maxs = mins[::-1]
                for j, value in zip(open_slots, mins):
                    lower[j] = value
                if upper is not None:
                    for j, value in zip(open_slots, maxs):
                        upper[j] = value
            key = (*lower, row.tail)
            low = key if low is None else min(key, low)
            if upper is not None:
                key = (*upper, row.tail)
                high = key if high is None else max(key, high)
        return low, high, row.copies

    def _lower_bound(self):
        placed = [(j, i, self.signs[j]) for j, i in enumerate(self.order) if i is not None]
        open_groups = [(group[0] in self.abelian, remaining,
                        [j for j in positions if self.order[j] is None])
                       for group, remaining, positions in zip(self.groups, self.remaining, self.slots)
                       if remaining]
        intervals = [self._interval(row, placed, open_groups) for row in self.rows]
        lowers = sorted(low for low, _, _ in intervals)
        if not self.has_varied_copies:
            return tuple((self.rows[0].copies, low) for low in lowers)
        uppers = sorted(high for _, high, _ in intervals)
        # The k-th exact sorted row key lies between the k-th sorted low and
        # high. Its own row interval intersects those bounds. Copies compare
        # before the key in output JSON, although they do not order the rows.
        return tuple(min((copies, max(low, row_low)) for row_low, row_high, copies in intervals
                         if row_low <= high and row_high >= low)
                     for low, high in zip(lowers, uppers))

    def _tick(self):
        self.steps += 1
        if self.steps > self.budget:
            raise IncompleteContent('Factor-permutation/sign search exceeds safe bound; reconcile manually')

    def _candidates(self, slots, depth, lower):
        if self.best is not None and lower > self.best:
            return
        if depth == len(slots):
            # Every interval is a singleton here, so the lower bound is exact.
            self.best = lower
            yield tuple(self.order), frozenset(i for i, sign in zip(self.order, self.signs) if sign < 0)
            return
        j = slots[depth]
        remaining = self.remaining[self.positions[j]]
        children = []
        for i in sorted(remaining):
            self.order[j] = i
            remaining.remove(i)
            for sign in self.sign_domains.get(i, (1,)):
                self._tick()
                self.signs[j] = sign
                key = self._lower_bound()
                if self.best is None or key <= self.best:
                    children.append((key, i, sign))
            remaining.add(i)
            self.order[j] = None
        for key, i, sign in sorted(children):
            self.order[j], self.signs[j] = i, sign
            remaining.remove(i)
            yield from self._candidates(slots, depth + 1, key)
            remaining.add(i)
            self.order[j] = None

    def run(self):
        slots = tuple(i for i, column in enumerate(self.order) if column is None)
        if self.reverse:
            slots = slots[::-1]
        if self.anchor is None:
            self._tick()
            yield from self._candidates(slots, 0, self._lower_bound())
            return
        group = next(i for i, cols in enumerate(self.groups) if self.anchor in cols)
        remaining = self.remaining[group]
        remaining.remove(self.anchor)
        placements = []
        for j in self.slots[group]:
            self.order[j] = self.anchor
            for sign in self.sign_domains[self.anchor]:
                self._tick()
                self.signs[j] = sign
                placements.append((self._lower_bound(), j, sign))
            self.order[j] = None
        for key, j, sign in sorted(placements):
            self.order[j], self.signs[j] = self.anchor, sign
            yield from self._candidates(tuple(i for i in slots if i != j), 0, key)
            self.order[j] = None


@lru_cache(maxsize=8)
def _minimizing_actions(encoded, groups, abelian, budget):
    fields = [(direct, dual, dict(charges), dict(comparisons), scalar, tail, copies)
              for direct, dual, charges, comparisons, scalar, tail, copies in encoded]
    search = _Search(fields, groups, abelian, budget)
    minimum = None
    winners = []
    for action in search.run():
        if search.best != minimum:
            minimum = search.best
            winners.clear()
        winners.append(action)
    return tuple(winners)


def bounded_actions(fields, groups, abelian, budget):
    """Yield the minimizing actions, retaining all assumption-coordinate ties.

    At a partial action, independently choose optimistic low and high keys
    for each row. Sorting order statistics preserves componentwise bounds.
    Prune only when no completion can attain the best known full payload.
    The cache is independent of assumption tags because every skipped sign
    symmetry fixes each individual row and column coordinate.
    """
    # The search keeps all next-column bounds on the recursion stack.
    if len(fields) * sum(map(len, groups)) ** 2 > budget:
        raise IncompleteContent('Factor-permutation/sign search exceeds safe bound; reconcile manually')
    encoded = tuple((direct, dual, tuple(sorted(charges.items())), tuple(sorted(comparisons.items())),
                     scalar, tail, copies)
                    for direct, dual, charges, comparisons, scalar, tail, copies in fields)
    yield from _minimizing_actions(encoded, tuple(groups), frozenset(abelian), budget)
