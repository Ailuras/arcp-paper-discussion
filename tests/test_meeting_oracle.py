"""下次组会抽签按排班日期、已结束自然周和中国放假调休表计算。"""
import unittest
from datetime import date, datetime
from tempfile import TemporaryDirectory
from unittest.mock import patch

from arcp import create_app
from arcp.config import Config
from arcp.extensions import db
from arcp.models import Paper
from arcp.oracle import calendar_effect, draw


class MeetingOracleTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        class TestConfig(Config):
            TESTING = MAIL_SUPPRESS_SEND = True
            SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
            PAPER_UPLOAD_FOLDER = tmp.name

        with patch('arcp.init_scheduler'):
            self.app = create_app(TestConfig)
        with self.app.app_context():
            self.addCleanup(db.engine.dispose)

    def oracle(self, today, schedule):
        with self.app.app_context():
            db.session.add_all(Paper(date=date.fromisoformat(day), presenter=name)
                               for day, name in schedule)
            db.session.commit()
        with patch('arcp.routes.main.datetime', wraps=datetime) as clock:
            clock.now.return_value = datetime.fromisoformat(today)
            response = self.app.test_client().get('/oracle')
        self.assertEqual(response.status_code, 200)
        self.assertIn('no-store', response.headers['Cache-Control'])
        return response.get_json()

    def test_next_date_and_all_its_speakers_across_years(self):
        result = self.oracle('2026-12-31', [
            ('2026-12-27', '上周日'), ('2026-12-28', '周一嘉宾'),
            ('2027-01-01', '讲者甲'), ('2027-01-01', '讲者乙'),
            ('2027-01-03', '周日嘉宾'), ('2027-01-04', '下周一'),
        ])
        self.assertEqual(result['date'], '2027-01-01')
        self.assertEqual(result['presenters'], ['讲者甲', '讲者乙'])
        self.assertEqual((result['observed'], result['active']), (1, 1))
        self.assertEqual((result['calendar'], result['chance']), ('元旦假期', 35))

    def test_only_counts_each_completed_week_once(self):
        days = ['2025-12-25', '2026-12-03', '2026-12-14', '2026-12-15',
                '2026-12-15', '2026-12-20', '2026-12-23', '2026-12-31']
        result = self.oracle('2026-12-26', [(day, '甲') for day in days])
        self.assertEqual((result['observed'], result['active']), (12, 2))
        self.assertEqual((result['calendar'], result['adjustment']), ('元旦前一天', -15))
        self.assertEqual(result['base'], round(50 + 40 * 2 / 12))
        self.assertEqual(result['chance'], result['base'] - 15)

    def test_no_schedule_or_only_past_dates(self):
        self.assertEqual(self.oracle('2027-01-03', []), {'date': None})
        self.assertEqual(self.oracle('2027-01-03', [('2026-12-30', '上次讲者')]), {'date': None})

    def test_no_history_and_long_pause(self):
        result = self.oracle('2026-12-21', [('2026-12-24', '甲')])
        self.assertEqual((result['observed'], result['chance']), (0, 70))
        result = self.oracle('2027-10-01', [('2027-10-01', '乙')])
        self.assertEqual((result['observed'], result['active'], result['chance']), (12, 0, 5))

    def test_calendar_uses_holidays_and_adjusted_workdays(self):
        for day, label, adjustment in [
            ('2025-10-08', '国庆节、中秋节假期', -55),
            ('2026-10-10', '国庆节调休补班', 0),
            ('2027-02-11', '春节假期', -55),
            ('2027-02-14', '春节调休补班', 0),
            ('2026-12-26', '周末', -20),
            ('2026-12-24', '普通工作日', 0),
        ]:
            with self.subTest(day=day):
                self.assertEqual(calendar_effect(date.fromisoformat(day)), (label, adjustment))
        self.assertIn('未收录', calendar_effect(date(2099, 1, 1))[0])

    def test_random_roll_includes_threshold(self):
        for roll, verdict in [(70, '开会签'), (71, '休会签')]:
            with patch('arcp.oracle.randint', return_value=roll) as rng:
                result = draw(date(2026, 12, 24), date(2026, 12, 21), [date(2026, 12, 7)])
            rng.assert_called_once_with(1, 100)
            self.assertEqual((result['chance'], result['roll'], result['verdict']), (70, roll, verdict))
