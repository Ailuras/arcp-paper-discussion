"""成员公开设置与旧库迁移。仅对临时 SQLite 数据库操作。"""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree

from flask import Flask
from sqlalchemy import text

from arcp.bootstrap import ensure_database
from arcp.cli import db_init
from arcp.extensions import db
from arcp.models import Member, Paper, User
from arcp.public_profiles import CAT_STYLES, pick_avatar


class ProfileMigrationTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = Flask(__name__)
        self.app.config.update(
            TESTING=True, MAIL_SUPPRESS_SEND=True,
            SQLALCHEMY_DATABASE_URI='sqlite:///:memory:', PAPER_UPLOAD_FOLDER=folder.name,
        )
        db.init_app(self.app)
        with self.app.app_context():
            self.addCleanup(db.engine.dispose)
        # 沿用旧库已保存的年级，不让本测试依赖运行月份。
        update = patch('arcp.bootstrap.auto_update_grades')
        update.start()
        self.addCleanup(update.stop)

    def test_init_has_no_fixed_people_or_sample_papers(self):
        self.app.cli.add_command(db_init)
        runner = self.app.test_cli_runner()
        for _ in range(2):
            result = runner.invoke(args=['db-init'])
            self.assertEqual(result.exit_code, 0, result.exception)
        with self.app.app_context():
            self.assertEqual(User.query.count(), 1)
            self.assertEqual(Member.query.count(), 0)
            self.assertEqual(Paper.query.count(), 0)

    def test_existing_ids_order_emails_and_visibility_survive_upgrades(self):
        with self.app.app_context():
            db.session.execute(text(
                'CREATE TABLE member (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, '
                'grade INTEGER NOT NULL, email TEXT, order_index INTEGER NOT NULL, archived BOOLEAN)'
            ))
            db.session.execute(text(
                "INSERT INTO member VALUES (81,'韩瑞',6,'original@example.test',5,0),"
                "(92,'未知组员',3,NULL,1,0),(104,'吕昆航',4,NULL,2,1),"
                "(117,'时微淳',1,'only-email@example.test',0,0)"
            ))
            db.session.execute(text(
                'CREATE TABLE paper (id INTEGER PRIMARY KEY, date DATE NOT NULL, '
                'presenter TEXT NOT NULL, title TEXT, created_at DATETIME, updated_at DATETIME)'
            ))
            db.session.execute(text(
                "INSERT INTO paper(id, date, presenter) VALUES (1,'2026-01-09','韩瑞'),"
                "(2,'2026-01-16','未知组员'),(3,'2026-01-23','吕昆航')"
            ))
            db.session.commit()
        ensure_database(self.app)
        with self.app.app_context():
            self.assertEqual([m.id for m in Member.query.filter_by(is_public=True)], [81])
            self.assertEqual([p.owner_id for p in Paper.query.order_by(Paper.id)], [81, 92, 104])
            member = db.session.get(Member, 81)
            self.assertEqual((member.grade, member.order_index, member.email), (6, 5, 'original@example.test'))
            self.assertEqual(member.homepage, 'https://ailuras.github.io/')
            avatars = {m.id: m.avatar for m in Member.query.all()}
            self.assertEqual(len(set(avatars.values())), 4)
            member.is_public = False
            member.topic = '更新过的方向'
            member.homepage = ''
            db.session.get(Member, 92).is_public = True
            db.session.commit()
        ensure_database(self.app)
        with self.app.app_context():
            self.assertEqual([m.id for m in Member.query.filter_by(is_public=True)], [92])
            member = db.session.get(Member, 81)
            self.assertEqual((member.topic, member.homepage), ('更新过的方向', ''))
            self.assertEqual({m.id: m.avatar for m in Member.query.all()}, avatars)

    def test_claim_migration_is_atomic_and_preserves_old_rows_and_attachments(self):
        with self.app.app_context():
            db.session.execute(text(
                'CREATE TABLE reimbursement_item (id INTEGER PRIMARY KEY, year INTEGER, '
                'quarter INTEGER, member_name TEXT, amount FLOAT, content TEXT, zip_filename TEXT, '
                'zip_original_filename TEXT, materials_complete BOOLEAN, teacher_acknowledged BOOLEAN, '
                'created_at DATETIME, updated_at DATETIME, CONSTRAINT uq_reimbursement_item_member_quarter '
                'UNIQUE (year, quarter, member_name))'
            ))
            db.session.execute(text(
                "INSERT INTO reimbursement_item VALUES(17,2025,2,'甲',28.50,'计算费用',"
                "'original.zip','材料.zip',1,1,'2025-05-05','2025-05-06')"
            ))
            db.session.execute(text('CREATE INDEX ix_claim_time ON reimbursement_item(created_at)'))
            db.session.commit()
            original = db.session.execute(text('SELECT * FROM reimbursement_item')).one()
        with patch('arcp.bootstrap.seed_publications', side_effect=RuntimeError('stop')), \
                self.assertRaisesRegex(RuntimeError, 'stop'):
            ensure_database(self.app)
        with self.app.app_context():
            self.assertEqual(db.session.execute(text('SELECT * FROM reimbursement_item')).one(), original)
        ensure_database(self.app)
        ensure_database(self.app)
        with self.app.app_context():
            saved = db.session.execute(text('SELECT * FROM reimbursement_item')).one()
            self.assertEqual(saved[:-1], tuple(original))
            self.assertIsNone(saved.owner_id)
            indexes = db.session.execute(text('PRAGMA index_list(reimbursement_item)')).all()
            self.assertEqual({index.name for index in indexes}, {'ix_claim_time', 'uq_item_owner_quarter'})
            self.assertEqual(db.session.execute(text('PRAGMA foreign_key_check')).all(), [])
            self.assertEqual(db.session.execute(text('PRAGMA integrity_check')).scalar(), 'ok')

    def test_more_than_twelve_members_have_distinct_stable_cats(self):
        sprite = Path(__file__).resolve().parents[1] / 'arcp/static/img/member-cats.svg'
        symbols = ElementTree.parse(sprite).findall('{http://www.w3.org/2000/svg}symbol')
        self.assertEqual({s.get('id') for s in symbols}, set(CAT_STYLES))
        slots, portraits = set(), set()
        for number in range(30):
            slot = pick_avatar(slots)
            member = Member(name=str(number), avatar=slot)
            portraits.add((member.avatar_style, member.avatar_hue))
            slots.add(slot)
            if number == 11:
                self.assertEqual({style for style, hue in portraits if not hue}, set(CAT_STYLES))
        self.assertEqual(len(portraits), 30)
