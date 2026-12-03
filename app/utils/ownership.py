"""工单归属与操作权限判定。

分层原则：
- 鉴权（utils/auth.py）解决「你是谁」——令牌解析、角色门槛。
- 归属（utils/ownership.py）解决「这张单跟你有没有关系」——资源级校验。

两者是正交的：登录成功不代表有权操作任意工单。

判定锚点统一为「工单所属的老人（order.elder_id）」：
- 老人本人 → elder_id == 本人
- 家属 → 与该老人存在绑定关系
因此老人与其绑定家属看到的工单集合天然一致。
"""

from ..models import DispatchRecord, Role
from ..services.binding_service import is_bound


def is_order_owner(user, order) -> bool:
    """是否为工单的发起人。"""
    return user.id == order.creator_id


def is_order_elder(user, order) -> bool:
    """是否为工单所属的老人本人。"""
    return user.id == order.elder_id


def is_bound_family(user, order) -> bool:
    """是否为该工单所属老人的家属（存在绑定关系）。"""
    return is_bound(user, order.elder_id)


def can_view_order(user, order) -> bool:
    """能否查看该工单。

    老人看所有关于自己的；家属看与该老人有绑定关系的全部工单；
    机构看全部；救护员仅能查看「自己已被呼叫过」的工单（否则无法得知现场地址与坐标）。
    """
    if user.role == Role.ORG:
        return True
    if user.role == Role.RESCUER:
        return (
            DispatchRecord.query.filter_by(
                order_id=order.id, rescuer_id=user.id
            ).first()
            is not None
        )
    if user.role == Role.ELDER:
        return is_order_elder(user, order)
    return is_bound_family(user, order)


def can_cancel_order(user, order) -> bool:
    """能否取消该工单。

    规则：老人本人可取消；家属仅能取消「自己发起的」工单——
    未绑定该老人则与该工单无关，连查看权都没有。
    """
    if user.role == Role.ELDER:
        return is_order_elder(user, order)
    if user.role == Role.RESCUER or user.role == Role.ORG:
        return False
    return is_order_owner(user, order) and is_bound_family(user, order)


def can_call_dispatch(user, order) -> bool:
    """能否对该工单发起就近派单呼叫。

    允许：家属、老人、机构。禁止救护员（响应方不得自行发起调度）。
    """
    if user.role == Role.RESCUER:
        return False
    if user.role == Role.ORG:
        return True
    return can_view_order(user, order)
