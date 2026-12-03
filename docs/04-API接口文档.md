# 04 API 接口文档

> Base URL：`/api/v1`　格式：JSON　鉴权：`Authorization: Bearer <token>`
> 统一响应：`{"code": 0, "msg": "ok", "data": {...}}`
> **业务失败仍返回 HTTP 200**，错误信息在 body 的 `code` 字段里；仅鉴权失败（401）与权限不足（403）返回真实 HTTP 状态码。

## 0. 角色与权限模型

| 角色 | 代号 | 说明 |
| --- | --- | --- |
| 老人 | `elder` | 求助主体，账号字段极少，适老化设计 |
| 家属 | `family` | 通过 `bound_elder_ids` 绑定多位老人（多对多） |
| 持证救护员 | `rescuer` | 响应方，注册时同步创建待审核档案 |
| 机构/社区 | `org` | 调度情况查看方 |

权限分三档：

| 档位 | 判定 | 适用接口 |
| --- | --- | --- |
| 公开 | 无鉴权 | register / login / health |
| 仅需登录 | `@login_required` | me / orders 全部 / notify 全部 / dispatch/mine |
| 限定角色 | `@role_required(...)` | rescuer/location、dispatch 的 accept/arrive/finish、family 全部 |

**资源级归属校验**（`app/utils/ownership.py`）：登录成功不代表有权操作任意工单。判定锚点统一为「工单所属的老人 `order.elder_id`」：

| 身份 | 可查看的工单 | 可取消的工单 |
| --- | --- | --- |
| 老人本人 | 所有 `elder_id` 为自己的 | 所有 `elder_id` 为自己的 |
| 家属 | 与该老人**存在绑定关系**的全部 | **仅自己发起**的（须同时是发起人 + 已绑定） |
| 机构 | 全部 | 不可 |
| 救护员 | **仅自己被呼叫过**的（`dispatch_record` 有记录） | 不可 |

> 因此**老人与其绑定家属看到的工单集合天然一致**（同为 `elder_id` 锚定）。查看是知情权，取消是决策权，二者范围不同。

## 1. 认证与账号 `/auth`

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/auth/register` | 公开 | 手机号+密码注册；`role=rescuer` 时同步创建待审核档案 |
| POST | `/auth/login` | 公开 | 登录，返回 token 与用户信息 |
| GET | `/auth/me` | 登录 | 当前用户信息（救护员附带 `rescuer_profile`） |
| POST | `/auth/rescuer/location` | 救护员 | 上报位置/在线状态/接单半径 |

注册请求示例：

```json
POST /api/v1/auth/register
{
  "phone": "13800000001",
  "password": "test123456",
  "role": "rescuer",
  "name": "张救护",
  "cert_type": "red_cross",
  "cert_no": "RC2026xxxx"
}
```

家属注册可携带 `bound_elder_ids` 数组建立绑定（**破坏性变更**：原 `bound_elder_id` 单值已废弃）：

```json
POST /api/v1/auth/register
{
  "phone": "13800000002",
  "password": "test123456",
  "role": "family",
  "name": "张女士",
  "bound_elder_ids": [1, 2]
}
```

> 所有角色的用户对象恒含 `bound_elder_ids` 字段（家属为已绑定列表，其余角色为空数组），前端可直接读取。

## 2. 家属绑定 `/family`

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/family/elders` | 家属 | 我绑定的老人列表 |
| POST | `/family/bind` | 家属 | 绑定一位老人 |
| DELETE | `/family/bind/{elder_id}` | 家属 | 解除绑定 |

```json
POST /api/v1/family/bind
{ "elder_id": 1 }
```

> ⚠️ **中期审查前建议不对小程序开放绑定接口**。当前只要知道老人 ID 即可绑定，进而查看其全部工单历史（含地址、坐标、AI 摘要）。正式开放前需补充「老人确认」或「绑定码」机制。

## 3. 求助工单 `/orders`

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/orders` | 老人/家属/机构 | 创建工单（核心接口，见下） |
| GET | `/orders` | 登录 | 我的工单列表（最近 50 条） |
| GET | `/orders/{id}` | 登录 | 工单详情（含派单记录） |
| POST | `/orders/{id}/cancel` | 登录 | 取消 |

**创建工单**（敲击触发时由硬件/小程序自动调用，老人无感知）：

```json
POST /api/v1/orders
{
  "trigger_type": "knock",          // knock 敲击 / voice 语音 / manual 手动
  "signals": {"knock_count": 3, "fall_detected": false},
  "transcript": "",                 // ASR 转写，可为空
  "latitude": 23.130, "longitude": 113.260,
  "elder_id": 1                     // 求助对象，见下方规则
}
```

**求助对象（`elder_id`）判定规则**：

| 发起人 | 规则 |
| --- | --- |
| 老人本人 | 自动取自己，请求体的 `elder_id` 被忽略 |
| 家属 | **必须已绑定该老人**；绑定 1 位可省略 `elder_id`，绑定 ≥2 位时**必须指定**，否则 400 |
| 机构 | 可代任意老人，必须显式指定 `elder_id` |

未绑定任何老人的家属调用本接口返回 **403**（与该老人无关）。

返回：工单对象 + AI 分级结果（`level / need_120 / summary / reason / confidence`），工单状态为 `dispatching`，可直接进入派单。

## 4. 就近派单 `/dispatch`

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/dispatch/orders/{id}/candidates` | 老人/家属/机构 | 附近可调度救护员（距离+评分排序）；**救护员不可** |
| POST | `/dispatch/orders/{id}/call` | 老人/家属/机构 | 向最近 N 名救护员发起呼叫，生成派单记录；**救护员不可** |
| GET | `/dispatch/mine` | 救护员 | 我的派单列表（含工单概要，`dispatch_id` 来源） |
| POST | `/dispatch/{dispatch_id}/accept` | 救护员 | 接单（工单转 accepted，通知家属） |
| POST | `/dispatch/{dispatch_id}/arrive` | 救护员 | 标记到达 |
| POST | `/dispatch/{dispatch_id}/finish` | 救护员 | 完成服务（累计接单数） |

呼叫返回示例：

```json
{
  "code": 0, "msg": "已呼叫 2 名救护员",
  "data": {
    "called": [
      {"rescuer_id": 7, "name": "张救护", "distance_km": 1.2, "rating": 4.9},
      {"rescuer_id": 12, "name": "李救护", "distance_km": 2.4, "rating": 4.7}
    ]
  }
}
```

> 救护员接单流程：轮询 `GET /dispatch/mine` 拿到 `dispatch_id` → 用它调 `accept`。
> 接单后救护员可查看该工单详情（`GET /orders/{id}`），因为地址与坐标在其中。

## 5. 三方通知 `/notify`

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/notify/orders/{id}` | 登录 | 触发通知：家属必达；`need_120=true` 或 L3 时包含 120 |
| GET | `/notify/orders/{id}` | 登录 | 该工单的通知记录（留痕审计） |

> 骨架阶段通知仅落库（`success=false`，接口形态不变）；接入微信订阅消息 / 短信 / 语音外呼后按通道返回结果更新。
> ⚠️ 当前建单流程**不会自动调用**通知接口，需显式 `POST /notify/orders/{id}` 触发。

## 6. 其他

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 服务健康检查（部署探针） |
| — | `flask --app run init-db` | 初始化数据表 |

## 7. 错误码约定

| code | HTTP | 含义 |
| --- | --- | --- |
| 0 | 200 | 成功 |
| 400 | 200 | 参数/业务校验失败 |
| 401 | **401** | 未登录或令牌过期 |
| 403 | **403** | 角色无权操作 / 无权访问该资源 |
| 404 | 200 | 资源不存在 |
| 409 | 200 | 状态冲突（如重复绑定） |
| 500 | 500 | 服务器内部错误（自动回滚事务） |
