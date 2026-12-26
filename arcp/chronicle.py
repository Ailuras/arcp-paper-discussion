"""按自然周整理讨论班历史排期。"""
from collections import defaultdict
from datetime import timedelta
from itertools import groupby


def build_chronicle(history, today):
    """从首条历史排期所在周排到昨天所在周，连续三周以上的空档单独标记。"""
    by_week = defaultdict(list)
    for paper in history:
        if paper.date < today:
            monday = paper.date - timedelta(days=paper.date.weekday())
            by_week[monday].append(paper)
    if not by_week:
        return []

    weeks = []
    start = min(by_week)
    while start < today:
        end = start + timedelta(days=6)
        papers = sorted(by_week.get(start, ()), key=lambda p: (p.date, p.id))
        state = 'met' if papers else 'empty'
        if not papers and end >= today:
            state = 'partial'
        weeks.append(dict(start=start, end=end, papers=papers, state=state))
        start += timedelta(weeks=1)

    # 未结束的本周不计入连续空档。
    for state, run in groupby(weeks, key=lambda week: week['state']):
        if state == 'empty':
            empty_weeks = list(run)
            if len(empty_weeks) >= 3:
                for week in empty_weeks:
                    week['state'] = 'gap'
    return weeks
