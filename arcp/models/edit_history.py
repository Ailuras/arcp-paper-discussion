"""只保存可公开编辑的字段。附件、身份和报销信息不进入历史。"""
from datetime import datetime

from sqlalchemy.orm import declared_attr, deferred

from arcp.extensions import db


class Editable:
    edit_version = db.Column(db.Integer, nullable=False, server_default='1')

    @declared_attr
    def __mapper_args__(cls):
        # Also catch two saves that both passed the form check before either committed.
        return {'version_id_col': cls.edit_version}

    @declared_attr
    def edit_history(cls):
        return deferred(db.Column(db.JSON))

    def remember_edit(self, before):
        if before == self.public_fields():
            return
        with db.session.no_autoflush:
            history = self.edit_history or []
        snapshot = dict(version=self.edit_version, values=before,
                        saved_at=datetime.now().strftime('%Y-%m-%d %H:%M'))
        # 保留首次修改前的原稿及最近 9 个旧版本，避免匿名编辑使历史无限增长。
        self.edit_history = [snapshot, *(history[:8] + history[-1:] if len(history) >= 10 else history)]
