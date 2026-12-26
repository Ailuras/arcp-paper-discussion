import unittest
from tempfile import TemporaryDirectory

from flask import Flask
from sqlalchemy import text

from arcp.bootstrap import ensure_database
from arcp.categories import CATEGORIES, historical_category
from arcp.extensions import db
from arcp.models import Paper


class HistoricalCategoryTest(unittest.TestCase):
    def test_representative_titles_in_display_order(self):
        examples = {
            'MCSAT Modulo Transcendental Arithmetics': 'SAT 与 SMT',
            'Generative Branching for Mixed-Integer Linear Programming': '约束规划与优化',
            'Disjoint projected enumeration for SAT and SMT without blocking clauses': '模型计数与枚举',
            'First-Order Theorem Proving and Vampire': '定理证明与验证',
            'Neurosymbolic Language Reasoning as Satisfiability Modulo Theory': '神经符号推理',
            'VISUAL PLANNING: LET’S THINK ONLY WITH IMAGES': '大模型与机器学习',
            'A simplified proof of ETH is false': '其他',
        }
        self.assertEqual(CATEGORIES, tuple(examples.values()))
        for title, expected in examples.items():
            with self.subTest(title=title):
                self.assertEqual(historical_category(title), expected)

    def test_no_partial_case_or_whitespace_matching(self):
        title = 'Incremental Inprocessing SAT Solving'
        self.assertEqual(historical_category(title), 'SAT 与 SMT')
        for unknown in (None, '', '待定', 'SAT Solving', title.lower(), title + ' ', title + ' II'):
            with self.subTest(title=unknown):
                self.assertEqual(historical_category(unknown), '其他')

    def test_legacy_table_is_categorized_only_on_first_upgrade(self):
        # 只初始化内存数据库，不启动应用的邮件或定时任务。
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        app = Flask(__name__)
        app.config.update(
            TESTING=True, MAIL_SUPPRESS_SEND=True,
            SQLALCHEMY_DATABASE_URI='sqlite:///:memory:', PAPER_UPLOAD_FOLDER=folder.name,
        )
        db.init_app(app)
        with app.app_context():
            self.addCleanup(db.engine.dispose)
            db.session.execute(text(
                'CREATE TABLE paper (id INTEGER PRIMARY KEY, date DATE NOT NULL, '
                'presenter TEXT NOT NULL, title TEXT, created_at DATETIME, updated_at DATETIME)'
            ))
            db.session.execute(text(
                "INSERT INTO paper (id, date, presenter, title) VALUES (:id, '2025-01-01', '甲', :title)"
            ), [
                dict(id=91, title='Rounding Meets Approximate Model Counting'),
                dict(id=92, title='Unlisted SAT paper'),
                dict(id=93, title=None),
            ])
            db.session.commit()

        ensure_database(app)
        with app.app_context():
            papers = Paper.query.order_by(Paper.id).all()
            self.assertEqual([p.category for p in papers], ['模型计数与枚举', '其他', '其他'])
            papers[0].category = '其他'
            papers[1].category = 'SAT 与 SMT'
            db.session.commit()

        ensure_database(app)
        with app.app_context():
            papers = Paper.query.order_by(Paper.id).all()
            self.assertEqual([p.category for p in papers], ['其他', 'SAT 与 SMT', '其他'])
