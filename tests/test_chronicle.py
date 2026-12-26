import unittest
from datetime import date
from types import SimpleNamespace

from arcp.chronicle import build_chronicle


def talk(day, number=1):
    return SimpleNamespace(date=date.fromisoformat(day), id=number)


class ChronicleTest(unittest.TestCase):
    def test_no_historical_papers(self):
        today = date(2026, 12, 28)
        self.assertEqual(build_chronicle([], today), [])
        self.assertEqual(build_chronicle([talk('2026-12-28'), talk('2026-12-29')], today), [])

    def test_year_boundary_and_multiple_talks(self):
        history = [talk('2027-01-01', 3), talk('2026-12-27', 2),
                   talk('2027-01-01', 1), talk('2026-12-28', 4)]
        weeks = build_chronicle(history, date(2027, 1, 4))
        self.assertEqual(len(weeks), 2)
        self.assertEqual(weeks[0]['start'], date(2026, 12, 21))
        self.assertEqual(weeks[0]['papers'], [history[1]])
        self.assertEqual(weeks[1], dict(
            start=date(2026, 12, 28), end=date(2027, 1, 3), state='met',
            papers=[history[3], history[2], history[0]],
        ))

    def test_incomplete_week_does_not_finish_a_gap(self):
        history = [talk('2026-12-27')]
        before = build_chronicle(history, date(2027, 1, 17))
        self.assertEqual([w['state'] for w in before], ['met', 'empty', 'empty', 'partial'])
        after = build_chronicle(history, date(2027, 1, 18))
        self.assertEqual([w['state'] for w in after], ['met', 'gap', 'gap', 'gap'])

    def test_gaps_stop_at_meetings_including_the_current_week(self):
        history = [talk('2026-12-27'), talk('2027-01-25'), talk('2027-02-08')]
        weeks = build_chronicle(history, date(2027, 2, 9))
        self.assertEqual([w['state'] for w in weeks], ['met'] + ['gap'] * 4 + ['met', 'empty', 'met'])
