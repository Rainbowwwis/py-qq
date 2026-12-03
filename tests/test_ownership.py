"""工单归属与操作权限测试。

覆盖规则：
1. 取消权限：发起人或求助老人本人；家属代建时老人与家属均可取消。
2. 查看权限：家属可见自己发起及所绑定老人的全部工单；救护员仅可见自己被呼叫过的。
3. 派单权限：家属/老人/机构可发起呼叫与查看候选；救护员不可。
4. 权限不足统一返回 HTTP 403。
"""

import pytest

from app.extensions import db
from app.models import DispatchRecord, DispatchStatus, HelpOrder, OrderStatus, Role


def _reg(client, phone, role, **extra):
    body = {'phone': phone, 'password': 'test123456', 'role': role, 'name': phone, **extra}
    data = client.post('/api/v1/auth/register', json=body).get_json()
    assert data['code'] == 0, data
    return data['data']


def _auth(token):
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture()
def world(client):
    """构造三个互不相关的家庭 + 一名救护员 + 一名机构。

    elder1/family1 属于老人 A；elder2/family2 属于老人 B。
    """
    elder1 = _reg(client, '13900000001', 'elder', latitude=23.13, longitude=113.26, address='A址')
    family1 = _reg(client, '13900000002', 'family', bound_elder_ids=[elder1['user']['id']])
    elder2 = _reg(client, '13900000003', 'elder', latitude=23.13, longitude=113.26, address='B址')
    family2 = _reg(client, '13900000004', 'family', bound_elder_ids=[elder2['user']['id']])
    rescuer = _reg(client, '13900000005', 'rescuer', cert_type='red_cross')
    org = _reg(client, '13900000006', 'org')

    return {
        'elder1': elder1, 'family1': family1,
        'elder2': elder2, 'family2': family2,
        'rescuer': rescuer, 'org': org,
    }


def _make_order(client, token, **body):
    payload = {'trigger_type': 'knock', 'signals': {'knock_count': 3}, **body}
    resp = client.post('/api/v1/orders', json=payload, headers=_auth(token))
    assert resp.get_json()['code'] == 0, resp.get_json()
    return resp.get_json()['data']['order']


# ---------- 规则一：取消权限 ----------

def test_family_created_order_cancelled_by_family(client, world):
    order = _make_order(client, world['family1']['token'])
    resp = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=_auth(world['family1']['token']))
    assert resp.status_code == 200
    assert resp.get_json()['data']['status'] == 'cancelled'


def test_family_created_order_cancelled_by_elder(client, world):
    """家属代建，老人本人也能取消。"""
    order = _make_order(client, world['family1']['token'])
    resp = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=_auth(world['elder1']['token']))
    assert resp.status_code == 200
    assert resp.get_json()['data']['status'] == 'cancelled'


def test_elder_created_order_cancelled_only_by_self(client, world):
    """老人自己建的单，只有老人本人能取消；家属不能。"""
    order = _make_order(client, world['elder1']['token'])
    resp = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=_auth(world['family1']['token']))
    assert resp.status_code == 403
    assert resp.get_json()['code'] == 403


def test_cannot_cancel_others_order(client, world):
    """B 家的家属不能取消 A 家的工单。"""
    order = _make_order(client, world['family1']['token'])
    resp = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=_auth(world['family2']['token']))
    assert resp.status_code == 403


# ---------- 规则二：查看权限 ----------

def test_family_sees_own_and_bound_elder_orders(client, world):
    """家属应看到：自己发起的 + 老人自己发起的（同一老人的全部）。"""
    made_by_family = _make_order(client, world['family1']['token'])
    made_by_elder = _make_order(client, world['elder1']['token'])

    resp = client.get('/api/v1/orders', headers=_auth(world['family1']['token']))
    ids = [o['id'] for o in resp.get_json()['data']]
    assert made_by_family['id'] in ids
    assert made_by_elder['id'] in ids


def test_family_cannot_see_other_family_orders(client, world):
    _make_order(client, world['family1']['token'])
    resp = client.get('/api/v1/orders', headers=_auth(world['family2']['token']))
    assert resp.get_json()['data'] == []


def test_rescuer_cannot_view_order_before_being_called(client, world):
    """救护员未被呼叫前看不到工单详情。"""
    order = _make_order(client, world['family1']['token'])
    resp = client.get(f"/api/v1/orders/{order['id']}", headers=_auth(world['rescuer']['token']))
    assert resp.status_code == 403


def test_rescuer_can_view_order_after_being_called(client, world):
    """救护员被呼叫后能看到该工单详情（需要地址与坐标赶去现场）。"""
    order = _make_order(client, world['family1']['token'])
    with client.application.app_context():
        db.session.add(
            DispatchRecord(
                order_id=order['id'],
                rescuer_id=world['rescuer']['user']['id'],
                distance_km=1.2,
                status=DispatchStatus.OFFERED,
            )
        )
        db.session.commit()

    resp = client.get(f"/api/v1/orders/{order['id']}", headers=_auth(world['rescuer']['token']))
    assert resp.status_code == 200
    assert resp.get_json()['data']['id'] == order['id']


def test_rescuer_list_only_shows_called_orders(client, world):
    order = _make_order(client, world['family1']['token'])
    other = _make_order(client, world['family2']['token'])
    with client.application.app_context():
        db.session.add(
            DispatchRecord(
                order_id=order['id'],
                rescuer_id=world['rescuer']['user']['id'],
                distance_km=1.2,
                status=DispatchStatus.OFFERED,
            )
        )
        db.session.commit()

    resp = client.get('/api/v1/orders', headers=_auth(world['rescuer']['token']))
    ids = [o['id'] for o in resp.get_json()['data']]
    assert ids == [order['id']]
    assert other['id'] not in ids


# ---------- 规则三：派单权限 ----------

def test_candidates_allowed_for_family_elder_org(client, world):
    order = _make_order(client, world['family1']['token'])
    for who in ('family1', 'elder1', 'org'):
        resp = client.get(
            f"/api/v1/dispatch/orders/{order['id']}/candidates",
            headers=_auth(world[who]['token']),
        )
        assert resp.status_code == 200, (who, resp.get_json())


def test_candidates_denied_for_rescuer(client, world):
    order = _make_order(client, world['family1']['token'])
    resp = client.get(
        f"/api/v1/dispatch/orders/{order['id']}/candidates",
        headers=_auth(world['rescuer']['token']),
    )
    assert resp.status_code == 403
    assert resp.get_json()['code'] == 403


def test_call_allowed_for_family_elder_org(client, world):
    order = _make_order(client, world['family1']['token'])
    for who in ('family1', 'elder1', 'org'):
        resp = client.post(
            f"/api/v1/dispatch/orders/{order['id']}/call",
            json={'limit': 3},
            headers=_auth(world[who]['token']),
        )
        assert resp.status_code == 200, (who, resp.get_json())


def test_call_denied_for_rescuer(client, world):
    order = _make_order(client, world['family1']['token'])
    resp = client.post(
        f"/api/v1/dispatch/orders/{order['id']}/call",
        json={'limit': 3},
        headers=_auth(world['rescuer']['token']),
    )
    assert resp.status_code == 403


def test_call_denied_for_other_family(client, world):
    """无关家属不能对别人家的工单发起呼叫。"""
    order = _make_order(client, world['family1']['token'])
    resp = client.post(
        f"/api/v1/dispatch/orders/{order['id']}/call",
        json={'limit': 3},
        headers=_auth(world['family2']['token']),
    )
    assert resp.status_code == 403


# ---------- 通知接口同样受归属约束 ----------

def test_cannot_view_others_notifications(client, world):
    order = _make_order(client, world['family1']['token'])
    resp = client.get(
        f"/api/v1/notify/orders/{order['id']}",
        headers=_auth(world['family2']['token']),
    )
    assert resp.status_code == 403


def test_owner_can_view_own_notifications(client, world):
    order = _make_order(client, world['family1']['token'])
    resp = client.get(
        f"/api/v1/notify/orders/{order['id']}",
        headers=_auth(world['family1']['token']),
    )
    assert resp.status_code == 200


# ---------- 未登录仍为 401 ----------

def test_anonymous_still_401(client, world):
    order = _make_order(client, world['family1']['token'])
    assert client.get(f"/api/v1/orders/{order['id']}").status_code == 401
    assert client.get(f"/api/v1/dispatch/orders/{order['id']}/candidates").status_code == 401
    assert client.post(f"/api/v1/orders/{order['id']}/cancel").status_code == 401
