"""工单归属与操作权限判定。

分层原则：
- 鉴权（utils/auth.py）解决「你是谁」——令牌解析、角色门槛。
- 归属（utils/ownership.py）解决「这张单跟你有没有关系」——资源级校验。

两者是正交的：登录成功不代表有权操作任意工单。
"""

from ..models import DispatchRecord, Role


def is_order_owner(user, order) -> bool:
    """是否为工单的发起人或求助老人本人。"""
    return user.id in (order.creator_id, order.elder_id)


def is_bound_family(user, order) -> bool:
    """是否为该老人的家属（通过 bound_elder_id 绑定）。"""
    return (
        user.role == Role.FAMILY
        and user.bound_elder_id is not None
        and user.bound_elder_id == order.elder_id
    )


def can_view_order(user, order) -> bool:
    """能否查看该工单。

    家属/老人看自己相关的全部工单；机构看全部；
    救护员仅能查看「自己已被呼叫过」的工单（否则无法得知现场地址与坐标）。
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
    return is_order_owner(user, order) or is_bound_family(user, order)


def can_cancel_order(user, order) -> bool:
    """能否取消该工单。

    规则：发起人或求助老人本人可取消。家属代为建单时，
    老人与家属均可取消（creator_id 与 elder_id 命中其一即可）。
    """
    return is_order_owner(user, order)


def can_call_dispatch(user, order) -> bool:
    """能否对该工单发起就近派单呼叫。

    允许：家属、老人、机构。禁止救护员（响应方不得自行发起调度）。
    """
    if user.role == Role.RESCUER:
        return False
    if user.role == Role.ORG:
        return True
    return is_order_owner(user, order) or is_bound_family(user, order)