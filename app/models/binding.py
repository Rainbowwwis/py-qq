"""家属—老人绑定关系（多对多）。

一个家属可绑定多位老人；一位老人也可有多位家属。
可见性、取消权、派单权一律以「是否绑定该工单所属的老人」为判定依据。
"""

from datetime import datetime, timezone

from ..extensions import db


class FamilyElderBinding(db.Model):
    __tablename__ = 'family_elder_binding'

    id = db.Column(db.Integer, primary_key=True)
    family_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    elder_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    family = db.relationship(
        'User', foreign_keys=[family_id], backref=db.backref('bound_elders', lazy='select')
    )
    elder = db.relationship(
        'User', foreign_keys=[elder_id], backref=db.backref('bound_families', lazy='select')
    )

    __table_args__ = (
        db.UniqueConstraint('family_id', 'elder_id', name='uq_family_elder'),
    )

    def to_dict(self) -> dict:
        return {
            'id': self.id,
            'family_id': self.family_id,
            'elder_id': self.elder_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
        }
