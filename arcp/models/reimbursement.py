from datetime import datetime
from arcp.extensions import db


class ReimbursementAssignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    year = db.Column(db.Integer, nullable=False)
    quarter = db.Column(db.Integer, nullable=False)
    student = db.Column(db.String(100), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.UniqueConstraint('year', 'quarter', name='uq_reimbursement_year_quarter'),
    )

    @property
    def quarter_label(self):
        return f'Q{self.quarter}'

    @property
    def date_range_label(self):
        ranges = {
            1: '1月 - 3月',
            2: '4月 - 6月',
            3: '7月 - 9月',
            4: '10月 - 12月',
        }
        return ranges.get(self.quarter, '')


class ReimbursementItem(db.Model):
    owner_id = db.Column(db.Integer, db.ForeignKey("member.id", ondelete="SET NULL"))
    id = db.Column(db.Integer, primary_key=True)
    year = db.Column(db.Integer, nullable=False)
    quarter = db.Column(db.Integer, nullable=False)
    member_name = db.Column(db.String(100), nullable=False)
    amount = db.Column(db.Float, nullable=False, default=0)
    content = db.Column(db.String(500), nullable=False)
    zip_filename = db.Column(db.String(255), nullable=False, default='')
    zip_original_filename = db.Column(db.String(255), nullable=False, default='')
    materials_complete = db.Column(db.Boolean, nullable=False, default=False)
    teacher_acknowledged = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        db.Index('uq_item_owner_quarter', 'year', 'quarter', 'owner_id', unique=True),
    )

    @property
    def quarter_label(self):
        return f'Q{self.quarter}'
