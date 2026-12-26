from datetime import date, datetime
from arcp.extensions import db
from arcp.models.edit_history import Editable


class Paper(Editable, db.Model):
    owner_id = db.Column(db.Integer, db.ForeignKey("member.id", ondelete="SET NULL"))
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, nullable=False)
    presenter = db.Column(db.String(100), nullable=False)
    # 论文名称可留空，由讲解人后续补充
    title = db.Column(db.String(200), nullable=True)
    category = db.Column(db.String(40), nullable=False, default='其他', server_default='其他')
    pdf_filename = db.Column(db.String(255), nullable=True)
    pdf_original_filename = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def has_pdf(self):
        return bool(self.pdf_filename)

    def public_fields(self):
        return dict(date=self.date.isoformat(), title=self.title, category=self.category)

    def restore_fields(self, fields):
        self.date = date.fromisoformat(fields['date'])
        self.title = fields['title']
        self.category = fields['category']
