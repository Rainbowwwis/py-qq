"""救护员发现派单的完整闭环测试。

链路：家属建单 → 呼叫 → 救护员在 /dispatch/mine 看到派单 →
用其中的 order_id 查看工单详情 → 接单。
"""


def _reg(client, phone, role, **extra):
    body = {'phone': phone, 'password': 'test123456', 'role': role, 'name': phone, **extra}
    data = client.post('/api/v1/auth/register', json=body).get_json()
    assert data['code'] == 0, data
    return data['data']


def _auth(token):
    return {'Authorization': f'Bearer {token}'}


def test_rescuer_finds_offer_without_being_told_order_id(client):
    """核心回归：救护员不需要家属告知 order_id，也能自行发现派单并接单。"""
    elder = _reg(client, '13600000001', 'elder', latitude=23.13, longitude=113.26, address='测试地址')
    family = _reg(client, '13600000002', 'family', bound_elder_ids=[elder['user']['id']])
    rescuer = _reg(client, '13600000003', 'rescuer', cert_type='red_cross')

    # 让救护员被 find_candidates 选中
    client.application.extensions['sqlalchemy'].session.execute(
        __import__('sqlalchemy').text(
            "UPDATE rescuer_profile SET online=1, verify_status='approved', "
            "latitude=23.1292, longitude=113.2644 WHERE user_id=:uid"
        ),
        {'uid': rescuer['user']['id']},
    )
    client.application.extensions['sqlalchemy'].session.commit()

    # 1. 家属建单
    r = client.post(
        '/api/v1/orders',
        json={'trigger_type': 'knock', 'signals': {'knock_count': 3}},
        headers=_auth(family['token']),
    ).get_json()
    order_id = r['data']['order']['id']

    # 2. 家属发起呼叫
    r = client.post(
        f'/api/v1/dispatch/orders/{order_id}/call',
        json={'limit': 3},
        headers=_auth(family['token']),
    ).get_json()
    assert r['code'] == 0, r
    assert len(r['data']['called']) == 1

    # 3. 救护员自行查询「我的派单」——不需要任何 order_id 提示
    mine = client.get('/api/v1/dispatch/mine', headers=_auth(rescuer['token']))
    assert mine.status_code == 200
    offers = mine.get_json()['data']
    assert len(offers) == 1
    offer = offers[0]
    dispatch_id = offer['id']

    # 派单里已经带上了工单概要，救护员不用再查就能看到分级与地址
    assert offer['order']['id'] == order_id
    assert offer['order']['level'] == 'L2'
    assert offer['order']['address'] == '测试地址'
    assert offer['status'] == 'offered'

    # 4. 用派单里的 order_id 查工单详情（此时已被呼叫过，权限放行）
    detail = client.get(f'/api/v1/orders/{order_id}', headers=_auth(rescuer['token']))
    assert detail.status_code == 200
    assert detail.get_json()['data']['latitude'] == 23.13

    # 5. 接单
    accept = client.post(
        f'/api/v1/dispatch/{dispatch_id}/accept',
        headers=_auth(rescuer['token']),
    )
    assert accept.status_code == 200
    assert accept.get_json()['data']['status'] == 'accepted'


def test_dispatch_mine_rejects_non_rescuer(client):
    """非救护员不能查「我的派单」。"""
    family = _reg(client, '13600000004', 'family')
    resp = client.get('/api/v1/dispatch/mine', headers=_auth(family['token']))
    assert resp.status_code == 403
