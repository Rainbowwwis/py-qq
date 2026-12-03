"""权限隔离回归测试：资源级归属校验（app/utils/ownership.py）。

覆盖四类越权：未登录、无关家属、救护员发起派单、非救护员访问 /dispatch/mine；
以及一条正向链路：救护员看「我的派单」→ 接单成功。
"""

from app.extensions import db
from app.models import RescuerProfile, VerifyStatus


def _register(client, phone, role, **extra):
    body = {'phone': phone, 'password': 'test123456', 'role': role, 'name': phone, **extra}
    resp = client.post('/api/v1/auth/register', json=body).get_json()
    assert resp['code'] == 0, resp
    return resp['data']


def _auth(token):
    return {'Authorization': f'Bearer {token}'}


def _create_order(client, token, **body):
    payload = {'trigger_type': 'knock', 'signals': {'knock_count': 3}, **body}
    resp = client.post('/api/v1/orders', json=payload, headers=_auth(token)).get_json()
    assert resp['code'] == 0, resp
    return resp['data']['order']


def test_order_detail_requires_login(client):
    """无令牌访问工单详情应返回 HTTP 401。"""
    elder = _register(client, '13900000001', 'elder', latitude=23.1292, longitude=113.2644)
    order = _create_order(client, elder['token'])

    resp = client.get(f"/api/v1/orders/{order['id']}")
    assert resp.status_code == 401
    assert resp.get_json()['code'] == 401


def test_unrelated_family_cannot_view_order(client):
    """家属只能看自己绑定的老人，跨老人查看应 403。"""
    elder_a = _register(client, '13900000002', 'elder', latitude=23.1292, longitude=113.2644)
    family_a = _register(
        client, '13900000003', 'family', bound_elder_ids=[elder_a['user']['id']]
    )
    elder_b = _register(client, '13900000004', 'elder', latitude=23.1292, longitude=113.2644)
    family_b = _register(
        client, '13900000005', 'family', bound_elder_ids=[elder_b['user']['id']]
    )

    order = _create_order(client, family_a['token'])

    resp = client.get(f"/api/v1/orders/{order['id']}", headers=_auth(family_b['token']))
    assert resp.status_code == 403
    assert resp.get_json()['code'] == 403

    # 本人的家属可以看
    ok_resp = client.get(f"/api/v1/orders/{order['id']}", headers=_auth(family_a['token']))
    assert ok_resp.get_json()['code'] == 0


def test_rescuer_cannot_call_dispatch(client):
    """响应方不得自行发起调度，救护员调用 /call 应 403。"""
    elder = _register(client, '13900000006', 'elder', latitude=23.1292, longitude=113.2644)
    rescuer = _register(client, '13900000007', 'rescuer')
    order = _create_order(client, elder['token'])

    resp = client.post(
        f"/api/v1/dispatch/orders/{order['id']}/call",
        json={'limit': 3},
        headers=_auth(rescuer['token']),
    )
    assert resp.status_code == 403
    assert resp.get_json()['code'] == 403


def test_non_rescuer_cannot_read_mine(client):
    """机构/家属调用 /dispatch/mine 应 403。"""
    org = _register(client, '13900000008', 'org')

    resp = client.get('/api/v1/dispatch/mine', headers=_auth(org['token']))
    assert resp.status_code == 403
    assert resp.get_json()['code'] == 403


def test_rescuer_reads_mine_then_accepts(app, client):
    """正向链路：救护员拿到 dispatch_id → accept 成功 → 工单转 accepted。"""
    elder = _register(client, '13900000011', 'elder', latitude=23.1292, longitude=113.2644)
    rescuer = _register(client, '13900000012', 'rescuer')
    order = _create_order(client, elder['token'])

    # 白盒准备：注册默认 pending + offline，find_candidates 只挑 approved 且 online 的
    profile = RescuerProfile.query.filter_by(user_id=rescuer['user']['id']).first()
    profile.verify_status = VerifyStatus.APPROVED
    profile.online = True
    profile.latitude = 23.1292
    profile.longitude = 113.2644
    db.session.commit()

    called = client.post(
        f"/api/v1/dispatch/orders/{order['id']}/call",
        json={'limit': 3},
        headers=_auth(elder['token']),
    ).get_json()
    assert called['code'] == 0, called

    mine = client.get('/api/v1/dispatch/mine', headers=_auth(rescuer['token'])).get_json()
    assert mine['code'] == 0, mine
    assert len(mine['data']) == 1, mine
    record = mine['data'][0]
    assert record['order_id'] == order['id']
    assert record['status'] == 'offered'
    assert 'address' in record['order']  # 工单概要已带回

    accept = client.post(
        f"/api/v1/dispatch/{record['id']}/accept", headers=_auth(rescuer['token'])
    ).get_json()
    assert accept['code'] == 0, accept
    assert accept['data']['status'] == 'accepted'

    detail = client.get(
        f"/api/v1/orders/{order['id']}", headers=_auth(rescuer['token'])
    ).get_json()
    assert detail['code'] == 0, detail
    assert detail['data']['status'] == 'accepted'
