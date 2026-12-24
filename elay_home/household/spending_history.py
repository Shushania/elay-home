"""Read-only comparisons inside one bound household. All amounts are integer kopecks."""

from calendar import monthrange
from collections import Counter
from datetime import timedelta
from typing import NamedTuple


def previous(day):
    return day.replace(day=1) - timedelta(days=1)


def windows(day):
    """Use whole months for month-end reviews and the same cutoff for partial months."""
    closed = monthrange(day.year, day.month)[1] == day.day
    end = day
    for _ in range(4):
        yield end.replace(day=1), end
        end = previous(end)
        if not closed:
            end = end.replace(day=min(day.day, end.day))


class Trend(NamedTuple):
    category: str
    spent: int
    baseline: int
    months: int
    payments: int

    @property
    def difference(self):
        return self.spent - self.baseline


class Review(NamedTuple):
    totals: Counter
    payers: Counter
    changes: list
    comparable: int
    count: int


def review(db, day, eligible, payer=None):
    """A missing category is unknown. Never turn a missing month into zero spend."""
    periods = []
    payers = Counter()
    count = 0
    counts = Counter()
    days = {}
    for start, end in windows(day):
        totals = Counter()
        for category, person, net, n, first, last, payments in db.execute(
            """SELECT category,payer,SUM(cents),COUNT(*),
                      MIN(CASE WHEN cents>0 THEN day END),MAX(CASE WHEN cents>0 THEN day END),
                      SUM(CASE WHEN cents>0 THEN 1 ELSE 0 END)
               FROM expenses WHERE day BETWEEN ? AND ? AND cancelled=0
               AND (? IS NULL OR payer=?) GROUP BY category,payer""",
            (str(start), str(end), payer, payer),
        ):
            totals[category] += net
            if not periods:
                payers[person] += net
                count += n
                if first:
                    days.setdefault(category, set()).update((first, last))
                counts[category] += payments
        periods.append(totals)
    current = periods[0]
    changes = []
    comparable = 0
    for category, spent in current.items():
        if category not in eligible or spent <= 0:
            continue
        past = sorted(row[category] for row in periods[1:] if row[category] > 0)
        if len(past) < 2:
            continue
        comparable += 1
        baseline = past[1] if len(past) == 3 else (sum(past) + 1) // 2
        if (
            len(days.get(category, ())) >= 2
            and spent - baseline >= 50000
            and spent * 5 >= baseline * 6
        ):
            changes.append(Trend(category, spent, baseline, len(past), counts[category]))
    changes.sort(key=lambda result: result.difference, reverse=True)
    return Review(current, payers, changes, comparable, count)
