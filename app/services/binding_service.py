"""家属—老人绑定关系的读写。

判定口径统一为「该家属是否与该老人存在绑定关系」，
不再依赖 user.bound_elder_id 单值字段。
"""

from ..extensions import db
from ..models import FamilyElderBinding, Role


def bound_elder_ids(user) -> list:
    """返回该家属绑定的老人 ID 列表；非家属返回空列表。"""
    if user is None or user.role != Role.FAMILY:
        return []
    rows = FamilyElderBinding.query.filter_by(family_id=user.id).all()
    return [row.elder_id for row in rows]


def is_bound(user, elder_id) -> bool:
    """该家属是否与该老人存在绑定关系。"""
    if user is None or user.role != Role.FAMILY or not elder_id:
        return False
    return (
        FamilyElderBinding.query.filter_by(family_id=user.id, elder_id=elder_id).first()
        is not None
    )


def bind_elder(user, elder_id) -> bool:
    """建立绑定。已存在则返回 False。"""
    if is_bound(user, elder_id):
        return False
    db.session.add(FamilyElderBinding(family_id=user.id, elder_id=elder_id))
    return True


def unbind_elder(user, elder_id) -> bool:
    """解除绑定。不存在该绑定则返回 False。"""
    row = FamilyElderBinding.query.filter_by(family_id=user.id, elder_id=elder_id).first()
    if row is None:
        return False
    db.session.delete(row)
    return True
