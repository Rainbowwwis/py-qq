"""家属绑定关系管理：一位家属可绑定多位老人。

绑定是「能否代该老人求助」的依据：
未绑定的家属与该老人无关，既不能建单，也不能查看或取消其工单。
"""

from flask import Blueprint, g, request

from ..extensions import db
from ..models import FamilyElderBinding, Role, User
from ..services.binding_service import bind_elder, bound_elder_ids, unbind_elder
from ..utils.auth import login_required, role_required
from ..utils.response import fail, ok

bp = Blueprint('family', __name__, url_prefix='/family')


@bp.get('/elders')
@role_required(Role.FAMILY)
def list_bound_elders():
    """列出我绑定的所有老人。"""
    user = g.current_user
    ids = bound_elder_ids(user)
    elders = User.query.filter(User.id.in_(ids)).all() if ids else []
    return ok([elder.to_dict() for elder in elders])


@bp.post('/bind')
@role_required(Role.FAMILY)
def bind():
    """绑定一位老人。elder_id 必须是系统中已存在的老人账号。"""
    body = request.get_json(silent=True) or {}
    elder_id = body.get('elder_id')
    if not elder_id:
        return fail('请指定要绑定的老人 ID')

    elder = db.session.get(User, elder_id)
    if not elder:
        return fail('老人账号不存在', code=404)
    if elder.role != Role.ELDER:
        return fail('该账号不是老人账号')

    user = g.current_user
    if not bind_elder(user, elder.id):
        return fail('已绑定该老人', code=409)
    db.session.commit()

    return ok(
        {'elder_id': elder.id, 'bound_elder_ids': bound_elder_ids(user)},
        msg='绑定成功',
    )


@bp.delete('/bind/<int:elder_id>')
@role_required(Role.FAMILY)
def unbind(elder_id: int):
    """解除与某位老人的绑定关系。"""
    user = g.current_user
    if not unbind_elder(user, elder_id):
        return fail('未绑定该老人', code=404)
    db.session.commit()

    return ok({'elder_id': elder_id, 'bound_elder_ids': bound_elder_ids(user)}, msg='已解除绑定')
