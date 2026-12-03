"""
敲敲救 · 权限隔离验证脚本

用途：验证「多角色令牌」方案在你的环境里真的成立。
      每个身份各持一枚独立令牌，互不覆盖；越权访问被正确拒绝。

用法：
    cd /d/knock-rescue
    .venv/Scripts/python.exe verify_roles.py

前置：服务已启动（双击 start_dev.bat）
"""

import json
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:5000"

# 固定测试账号（与 Apifox 环境变量约定一致）
ACCOUNTS = {
    "elder": ("13800000001", "test123456"),
    "family": ("13800000002", "test123456"),
    "rescuer": ("13800000007", "test123456"),
}

passed, failed = 0, 0


def call(method, path, data=None, token=None):
    """发起请求，返回 (http_status, body_dict)。"""
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(data).encode("utf-8") if data is not None else None,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def check(label, condition, detail=""):
    global passed, failed
    if condition:
        passed += 1
        print(f"  [通过] {label}")
    else:
        failed += 1
        print(f"  [失败] {label}  {detail}")


print("=" * 60)
print("敲敲救 · 多角色令牌与权限隔离验证")
print("=" * 60)

# ---- 1. 三个身份各自登录，取令牌 ----
print("\n1. 登录三个角色，取各自令牌")
tokens = {}
for role, (phone, pwd) in ACCOUNTS.items():
    status, body = call("POST", "/api/v1/auth/login", {"phone": phone, "password": pwd})
    if body.get("code") == 0:
        tokens[role] = body["data"]["token"]
        uid = body["data"]["user"]["id"]
        print(f"   {role:8} uid={uid} token={body['data']['token'][:26]}...")
    else:
        print(f"   {role:8} 登录失败：{body.get('msg')}")

if len(tokens) < 2:
    print("\n可用账号不足，先执行：双击 reset_db.bat 清库后重试")
    print("（或先用 Apifox 注册对应角色）")
    raise SystemExit(1)

# ---- 2. 令牌互不相同 ----
print("\n2. 各角色令牌互不相同")
check("三枚令牌互不相同", len(set(tokens.values())) == len(tokens))

# ---- 3. 老人可建单 ----
print("\n3. 老人令牌调用建单")
status, body = call(
    "POST", "/api/v1/orders",
    {"trigger_type": "knock", "signals": {"knock_count": 3},
     "latitude": 23.1292, "longitude": 113.2644},
    tokens.get("elder"),
)
check("老人建单成功", body.get("code") == 0, str(body.get("msg")))
check("分级为 L2", body.get("data", {}).get("order", {}).get("level") == "L2")
order_id = body.get("data", {}).get("order", {}).get("id")

# ---- 4. 救护员建单应被拒 ----
print("\n4. 救护员令牌调用建单（业务上不允许）")
status, body = call(
    "POST", "/api/v1/orders",
    {"trigger_type": "voice", "transcript": "老人胸痛",
     "latitude": 23.1292, "longitude": 113.2644},
    tokens.get("rescuer"),
)
check("救护员建单被拒绝", body.get("code") == 400, str(body))
check("错误信息为缺少老人账号", "缺少老人账号" in str(body.get("msg", "")))

# ---- 5. 救护员专属接口：救护员可以，老人不行 ----
print("\n5. 救护员专属接口 POST /auth/rescuer/location")
status, body = call(
    "POST", "/api/v1/auth/rescuer/location",
    {"latitude": 23.1245, "longitude": 113.2801, "online": True},
    tokens.get("rescuer"),
)
check("救护员可上报位置", body.get("code") == 0, str(body))
check("在线状态已更新", (body.get("data") or {}).get("online") is True)

status, body = call(
    "POST", "/api/v1/auth/rescuer/location", {"online": True}, tokens.get("elder")
)
check("老人被拒绝（HTTP 403）", status == 403, f"实际 HTTP {status}")
check("错误码为 403", body.get("code") == 403)

# ---- 6. 无令牌访问受保护接口 ----
print("\n6. 不带令牌访问受保护接口")
status, body = call("GET", "/api/v1/auth/me")
check("未登录被拒绝（HTTP 401）", status == 401, f"实际 HTTP {status}")
check("错误码为 401", body.get("code") == 401)

# ---- 7. 候选救护员（需先有 online + approved 的救护员）----
print("\n7. 查询候选救护员")
if order_id:
    status, body = call(
        "GET", f"/api/v1/dispatch/orders/{order_id}/candidates", None, tokens.get("elder")
    )
    check("候选查询成功", body.get("code") == 0, str(body))
    n = len(body.get("data") or [])
    print(f"   候选数量：{n}")
    if n == 0:
        print("   （提示：verify_status 默认为 pending，"
              "需改为 approved 才会被调度到）")

# ---- 汇总 ----
print("\n" + "=" * 60)
print(f"验证完成：通过 {passed} 项，失败 {failed} 项")
print("=" * 60)
raise SystemExit(1 if failed else 0)
