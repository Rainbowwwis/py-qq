"""多对多绑定关系下的权限测试。

覆盖用户的新规则：
1. 一位家属可绑定多位老人；一位老人可有多位家属。
2. 未绑定的家属与该老人无关——不能建单、不能查看、不能取消。
3. 老人与其绑定家属看到的工单集合完全一致。
"""

import pytest

from app.extensions import db
from app.models import DispatchRecord, DispatchStatus, HelpOrder, OrderStatus, Role, User
from app.services.binding_service import bind_elder


def _reg(client, phone, role, **extra):
    body = {'phone': phone, 'password': 'test123456', 'role': role, 'name': phone, **extra}
    data = client.post('/api/v1/auth/register', json=body).get_json()
    assert data['code'] == 0, data
    return data['data']


def _auth(token):
    return {'Authorization': f'Bearer {token}'}


@pytest.fixture()
def world(client):
    """老人 A（+家属 F1、F2）、老人 B（+家属 F3）、未绑定家属 F4、救护员、机构。"""
    elder_a = _reg(client, '13800000001', 'elder', latitude=23.13, longitude=113.26, address='A址')
    elder_b = _reg(client, '13800000002', 'elder', latitude=23.14, longitude=113.27, address='B址')
    family_f1 = _reg(client, '13800000003', 'family')
    family_f2 = _reg(client, '13800000004', 'family')
    family_f3 = _reg(client, '13800000005', 'family')
    family_f4 = _reg(client, '13800000006', 'family')
    rescuer = _reg(client, '13800000007', 'rescuer', cert_type='red_cross')
    org = _reg(client, '13800000008', 'org')

    with client.application.app_context():
        # F1 绑定 A 和 B（一位家属绑定多位老人）
        f1 = db.session.get(User, family_f1['user']['id'])
        f2 = db.session.get(User, family_f2['user']['id'])
        f3 = db.session.get(User, family_f3['user']['id'])
        bind_elder(f1, elder_a['user']['id'])
        bind_elder(f1, elder_b['user']['id'])
        # F2 只绑定 A（一位老人有多位家属）
        bind_elder(f2, elder_a['user']['id'])
        # F3 只绑定 B
        bind_elder(f3, elder_b['user']['id'])
        db.session.commit()

    return {
        'elder_a': elder_a, 'elder_b': elder_b,
        'f1': family_f1, 'f2': family_f2, 'f3': family_f3, 'f4': family_f4,
        'rescuer': rescuer, 'org': org,
    }


def _make_order(client, token, **body):
    payload = {'trigger_type': 'knock', 'signals': {'knock_count': 3}, **body}
    resp = client.post('/api/v1/orders', json=payload, headers=_auth(token))
    assert resp.get_json()['code'] == 0, resp.get_json()
    return resp.get_json()['data']['order']


def _list_ids(client, token):
    resp = client.get('/api/v1/orders', headers=_auth(token))
    return sorted(o['id'] for o in resp.get_json()['data'])


# ---------- 规则一：多对多绑定 ----------

def test_family_can_bind_multiple_elders(client, world):
    resp = client.get('/api/v1/family/elders', headers=_auth(world['f1']['token']))
    assert resp.status_code == 200
    ids = sorted(e['id'] for e in resp.get_json()['data'])
    assert ids == sorted([world['elder_a']['user']['id'], world['elder_b']['user']['id']])


def test_elder_can_have_multiple_families(client, world):
    """F1 与 F2 都绑定老人 A，两人看到的工单集合应完全一致。"""
    order = _make_order(client, world['elder_a']['token'])
    assert _list_ids(client, world['elder_a']['token']) == [order['id']]
    assert _list_ids(client, world['f2']['token']) == [order['id']]


def test_register_with_bound_elder_ids_list(client):
    """注册时可通过 bound_elder_ids 一次性绑定多位老人。"""
    elder1 = _reg(client, '13800000011', 'elder', latitude=23.13, longitude=113.26)
    elder2 = _reg(client, '13800000012', 'elder', latitude=23.13, longitude=113.26)
    fam = _reg(
        client, '13800000013', 'family',
        bound_elder_ids=[elder1['user']['id'], elder2['user']['id']],
    )
    ids = sorted(fam['user']['bound_elder_ids'])
    assert ids == sorted([elder1['user']['id'], elder2['user']['id']])


# ---------- 规则二：未绑定则完全无关 ----------

def test_unbound_family_cannot_create_order(client, world):
    """F4 未绑定任何老人，不能建单。"""
    resp = client.post(
        '/api/v1/orders',
        json={'trigger_type': 'knock', 'signals': {'knock_count': 3},
              'elder_id': world['elder_a']['user']['id']},
        headers=_auth(world['f4']['token']),
    )
    assert resp.status_code == 403


def test_unbound_family_cannot_view_order(client, world):
    """F4 未绑定老人 A，看不到 A 的工单详情。"""
    order = _make_order(client, world['elder_a']['token'])
    resp = client.get(f"/api/v1/orders/{order['id']}", headers=_auth(world['f4']['token']))
    assert resp.status_code == 403


def test_unbound_family_cannot_cancel_order(client, world):
    """F4 未绑定老人 A，不能取消 A 的工单。"""
    order = _make_order(client, world['elder_a']['token'])
    resp = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=_auth(world['f4']['token']))
    assert resp.status_code == 403


def test_family_bound_to_other_elder_cannot_target_this_elder(client, world):
    """F3 只绑定 B，不能给 A 建单。"""
    resp = client.post(
        '/api/v1/orders',
        json={'trigger_type': 'knock', 'signals': {'knock_count': 3},
              'elder_id': world['elder_a']['user']['id']},
        headers=_auth(world['f3']['token']),
    )
    assert resp.status_code == 403


def test_unbound_family_list_is_empty(client, world):
    _make_order(client, world['elder_a']['token'])
    assert _list_ids(client, world['f4']['token']) == []


# ---------- 规则三：老人与家属看到一致的集合 ----------

def test_elder_and_bound_family_see_identical_sets(client, world):
    """核心断言：老人 A、F1、F2 看到的工单集合完全相同。"""
    o_a1 = _make_order(client, world['elder_a']['token'])
    o_a2 = _make_order(client, world['f2']['token'])          # F2 代建
    # F1 绑定 A 和 B，绑定多位时必须显式指定求助对象
    o_b1 = _make_order(client, world['f1']['token'], elder_id=world['elder_b']['user']['id'])

    set_elder = set(_list_ids(client, world['elder_a']['token']))
    set_f1_a = {o for o in _list_ids(client, world['f1']['token']) if o in (o_a1['id'], o_a2['id'])}
    set_f2 = set(_list_ids(client, world['f2']['token']))

    assert set_elder == {o_a1['id'], o_a2['id']}
    assert set_f1_a == set_elder
    assert set_f2 == set_elder


def test_family_sees_all_elders_they_are_bound_to(client, world):
    """F1 绑定 A 和 B，能看到两边的工单。"""
    o_a = _make_order(client, world['elder_a']['token'])
    o_b = _make_order(client, world['elder_b']['token'])
    assert set(_list_ids(client, world['f1']['token'])) == {o_a['id'], o_b['id']}


# ---------- 取消权限 ----------

def test_creator_family_can_cancel(client, world):
    order = _make_order(client, world['f2']['token'])
    resp = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=_auth(world['f2']['token']))
    assert resp.status_code == 200
    assert resp.get_json()['data']['status'] == 'cancelled'


def test_elder_can_cancel_family_created_order(client, world):
    order = _make_order(client, world['f2']['token'])
    resp = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=_auth(world['elder_a']['token']))
    assert resp.status_code == 200


def test_elder_created_order_not_cancellable_by_other_family(client, world):
    """F1 也绑定 A，但 A 自己建的单只能由 A 取消。"""
    order = _make_order(client, world['elder_a']['token'])
    resp = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=_auth(world['f1']['token']))
    assert resp.status_code == 403


def test_family_cannot_cancel_other_elder_order(client, world):
    order = _make_order(client, world['elder_a']['token'])
    resp = client.post(f"/api/v1/orders/{order['id']}/cancel", headers=_auth(world['f3']['token']))
    assert resp.status_code == 403


# ---------- 派单权限 ----------

def test_unbound_family_cannot_call_dispatch(client, world):
    order = _make_order(client, world['elder_a']['token'])
    resp = client.post(
        f"/api/v1/dispatch/orders/{order['id']}/call",
        json={'limit': 3}, headers=_auth(world['f4']['token']),
    )
    assert resp.status_code == 403


def test_bound_family_can_call_dispatch(client, world):
    order = _make_order(client, world['elder_a']['token'])
    resp = client.post(
        f"/api/v1/dispatch/orders/{order['id']}/call",
        json={'limit': 3}, headers=_auth(world['f2']['token']),
    )
    assert resp.status_code == 200


# ---------- 通知接口 ----------

def test_unbound_family_cannot_view_notifications(client, world):
    order = _make_order(client, world['elder_a']['token'])
    resp = client.get(f"/api/v1/notify/orders/{order['id']}", headers=_auth(world['f4']['token']))
    assert resp.status_code == 403


def test_bound_family_can_view_notifications(client, world):
    order = _make_order(client, world['elder_a']['token'])
    resp = client.get(f"/api/v1/notify/orders/{order['id']}", headers=_auth(world['f2']['token']))
    assert resp.status_code == 200


# ---------- 绑定管理接口 ----------

def test_bind_and_unbind_endpoints(client, world):
    resp = client.post(
        '/api/v1/family/bind', json={'elder_id': world['elder_b']['user']['id']},
        headers=_auth(world['f2']['token']),
    )
    assert resp.status_code == 200
    assert world['elder_b']['user']['id'] in resp.get_json()['data']['bound_elder_ids']

    resp = client.delete(
        f"/api/v1/family/bind/{world['elder_b']['user']['id']}",
        headers=_auth(world['f2']['token']),
    )
    assert resp.status_code == 200
    assert world['elder_b']['user']['id'] not in resp.get_json()['data']['bound_elder_ids']


def test_cannot_bind_to_non_elder(client, world):
    resp = client.post(
        '/api/v1/family/bind', json={'elder_id': world['org']['user']['id']},
        headers=_auth(world['f4']['token']),
    )
    assert resp.get_json()['code'] == 400


# ---------- 救护员例外不变 ----------

def test_rescuer_can_view_after_being_called(client, world):
    order = _make_order(client, world['elder_a']['token'])
    with client.application.app_context():
        db.session.add(
            DispatchRecord(
                order_id=order['id'], rescuer_id=world['rescuer']['user']['id'],
                distance_km=1.2, status=DispatchStatus.OFFERED,
            )
        )
        db.session.commit()
    resp = client.get(f"/api/v1/orders/{order['id']}", headers=_auth(world['rescuer']['token']))
    assert resp.status_code == 200
