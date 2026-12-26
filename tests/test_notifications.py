"""多篇同日讲解共用一封密送邮件。"""
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Event
from tempfile import TemporaryDirectory
from unittest.mock import patch

from arcp import create_app
from arcp.config import Config
from arcp.extensions import db, mail
from arcp.models import EmailConfig, Member, Paper, SentNotification, User
from arcp.scheduler import send_notification


class NotificationTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)

        class TestConfig(Config):
            TESTING = MAIL_SUPPRESS_SEND = True
            MAIL_DEFAULT_SENDER = 'sender@example.test'
            SQLALCHEMY_DATABASE_URI = f'sqlite:///{tmp.name}/mail.sqlite3'
            PAPER_UPLOAD_FOLDER = tmp.name

        with patch('arcp.init_scheduler'):
            self.app = create_app(TestConfig)
        now = datetime.now()
        self.now = now
        with self.app.app_context():
            self.addCleanup(db.engine.dispose)
            admin = User(username='test-admin', is_admin=True)
            admin.set_password('test-password')
            db.session.add_all([
                admin,
                EmailConfig(days_before=1, notification_time=now.time()),
                Member(name='甲', email='a@example.test'),
                Member(name='乙', email='b@example.test'),
                Member(name='丙', email='c@example.test', archived=True),
            ])
            for day, speaker, title in [(1, '甲', 'Talk A'), (1, '乙', 'Talk B'),
                                        (2, '乙', 'Talk C'), (2, '甲', 'Talk D')]:
                db.session.add(Paper(date=now.date() + timedelta(days=day),
                                     presenter=speaker, title=title))
            db.session.commit()

    def assert_digest(self, messages):
        self.assertEqual(len(messages), 1)
        message = messages[0]
        self.assertCountEqual(message.bcc, ['a@example.test', 'b@example.test'])
        self.assertFalse(message.recipients or message.cc)
        self.assertIn('甲、乙', message.subject)
        for title in ('Talk A', 'Talk B', 'Talk C', 'Talk D'):
            self.assertEqual(message.body.count(title), 1)
            self.assertEqual(message.html.count(title), 1)

    def test_scheduled_notification(self):
        with mail.record_messages() as messages, patch('arcp.scheduler.datetime') as clock:
            clock.now.return_value = self.now
            send_notification(self.app)
            send_notification(self.app)
        self.assert_digest(messages)
        with self.app.app_context():
            self.assertEqual(SentNotification.query.count(), 2)

    def test_concurrent_checks_do_not_repeat_mail_while_delivery_is_in_progress(self):
        started, release = Event(), Event()

        def delivery(message):
            started.set()
            release.wait(5)

        with patch('arcp.scheduler.mail.send', side_effect=delivery) as send, \
                patch('arcp.scheduler.datetime') as clock, ThreadPoolExecutor(max_workers=4) as workers:
            clock.now.return_value = self.now
            first = workers.submit(send_notification, self.app)
            try:
                self.assertTrue(started.wait(5))
                others = [workers.submit(send_notification, self.app) for _ in range(3)]
                for task in others:
                    task.result(timeout=4)
            finally:
                release.set()
            first.result()
            send.assert_called_once()
        with self.app.app_context():
            self.assertEqual(SentNotification.query.count(), 2)

    def test_delivery_failure_releases_only_this_attempt_for_retry(self):
        with self.app.app_context():
            db.session.add(SentNotification(paper_id=1, sent_date=self.now.date()))
            db.session.commit()
        with patch('arcp.scheduler.datetime') as clock, mail.record_messages() as messages:
            clock.now.return_value = self.now
            with patch('arcp.scheduler.mail.send', side_effect=OSError('offline')), \
                    self.assertLogs(self.app.logger, level='ERROR'):
                send_notification(self.app)
            with self.app.app_context():
                self.assertEqual(SentNotification.query.one().paper_id, 1)
            send_notification(self.app)
            self.assertEqual(len(messages), 1)
            self.assertIn('Talk B', messages[0].body)
            self.assertNotIn('Talk A', messages[0].body)

    def test_admin_notification(self):
        client = self.app.test_client()

        def csrf_token(page):
            return re.search(r'name="csrf_token"\s+value="([^"]+)"', client.get(page).text)[1]

        client.post('/admin/login', data={'username': 'test-admin', 'password': 'test-password',
                                          'csrf_token': csrf_token('/admin/login')})
        with mail.record_messages() as messages:
            response = client.post('/admin/send_notification_now',
                                   data={'csrf_token': csrf_token('/admin')})
        self.assertEqual(response.location, '/admin')
        self.assert_digest(messages)
