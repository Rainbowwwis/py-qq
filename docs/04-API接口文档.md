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
| 仅需登录 | `@login_required` | me / orders 全部 / notify 全部 / candidates / call |
| 限定角色 | `@role_required(...)` | rescuer/location、dispatch/mine、dispatch 的 accept/arrive/finish、family 全部 |

> 注意 `candidates` / `call` 只是 `@login_required`，**角色限制是在函数体内用 `can_call_dispatch` 做的资源级校验**（救护员会被 403 拦下），不是装饰器层面的。

**资源级归属校验**（`app/utils/ownership.py`）：登录成功不代表有权操作任意工单。判定锚点统一为「工单所属的老人 `order.elder_id`」：

| 身份 | 可查看的工单 | 可取消的工单 | 可发起派单 |
| --- | --- | --- | --- |
| 老人本人 | 所有 `elder_id` 为自己的 | 所有 `elder_id` 为自己的 | 与查看同 |
| 家属 | 与该老人**存在绑定关系**的全部 | **仅自己发起**的（须同时是发起人 + 已绑定） | 与查看同 |
| 机构 | **全部**（⚠️ 见下方待议项） | 不可 | 是 |
| 救护员 | **仅自己被呼叫过**的（`dispatch_record` 有记录） | 不可 | 不可 |

> 因此**老人与其绑定家属看到的工单集合天然一致**（同为 `elder_id` 锚定）。查看是知情权，取消是决策权，二者范围不同。

### ⚠️ 待组会确认的权限问题

以下三条已识别、方案待定，组会需给出结论（详见 `docs/02-系统架构说明.md`）：

1. **机构可见范围过大**——`GET /orders` 中机构直接 `pass`（不��滤），能看全站每一张工单的地址、坐标、AI 摘要、老人 ID。预期应为「仅看与自己救护员相关（或自己创建）的工单」。
2. **机构注册无审核**——注册接口只校验 `role` 取值合法性，机构账号注册即可用，等同于把上述全站权限直接开放。需引入审核流程。
3. **机构不能取消工单**——`can_cancel_order` 对机构直接返回 `False`，机构建的单自己也无法取消。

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

### ⚠️ 关于 `GET /auth/me` 不返回 token（常见误解）

`/me` 的职责是「告诉我我是谁」，返回的是**用户信息**，**不包含 token**——这是正确的设计，不是 bug：

| 情况 | 响应 |
| --- | --- |
| 令牌有效 | `code=0` + 用户信息对象（**无 token 字段**） |
| 令牌缺失/失效 | `code=401` + `msg="未登录或登录已过期"`，`data=null` |

**令牌是这个接口的输入凭证，不是它的输出结果。** 如果 `/me` 返回了 `data=null`，说明请求头没带上有效令牌，需要检查：

1. 请求头是否形如 `Authorization: Bearer <token>`（`Bearer` 后**有且仅有一个空格**）
2. 令牌是否已过期（有效期 7 天）
3. 令牌是否来自本次登录（数据库重建后旧令牌会失效）

### ⚠️ 待组会确认的认证问题

1. **仅支持手机号登录，暂不支持邮箱**——`User` 模型**没有 `email` 字段**，`User` schema 属性为 `id / phone / name / role / address / latitude / longitude / bound_elder_ids`。若要支持「手机号 or 邮箱」登录，需新增 `email` 列（含唯一索引、允许为空）+ 注册参数 + 登录接口改为二选一查找，并配一条迁移脚本。需先确定：邮箱是必填还是选填？（老人可能根本没有邮箱）
2. **令牌无主动失效机制**——令牌有效期 7 天（`TOKEN_MAX_AGE`），由 `itsdangerous` 签名（**不是 JWT**，服务端无法直接撤销），且**没有登出接口**、改密码后旧令牌仍然有效。需讨论是否补登出接口 / 缩短有效期 / 引入 refresh token。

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

**工单状态机**：

```
pending → dispatching → accepted → arrived → finished
                ↓          ↓         ↓
            cancelled（中间态可取消；finished / cancelled 不可取消）
```

**列表接口的可见性**（`GET /orders` 按角色过滤，**上限 50 条**）：

| 角色 | 过滤条件 |
| --- | --- |
| 老人 | `elder_id == 自己` |
| 家属 | `elder_id ∈ 我的绑定集合`（无绑定则返回空数组） |
| 机构 | **不过滤，返回全部**（⚠️ 待议） |
| 救护员 | 仅 `dispatch_record` 中自己被呼叫过的工单 |

### ⚠️ 待组会确认的工单问题

1. **缺少关键字搜索与分页**——列表硬编码 `.limit(50)`，无关键字、无页码、无按等级/状态筛选。预期应支持按老人姓名、电话、地址、工单号搜索，并支持分页。
2. **`elder_id` 未校验指向的角色**——建单时只查账号是否存在，**未校验该账号 `role == elder`**，机构可能把工单挂到家属或救护员账号上造成数据错乱。
3. **建单失败码风格不统一**——家属未绑定返回 `403/HTTP 403`，而机构缺 `elder_id` 返回 `400/HTTP 200`，同类"参数/关系不满足"走了两套约定。

## 4. 就近派单 `/dispatch`

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | `/dispatch/orders/{id}/candidates` | 老人/家属/机构 | 附近可调度救护员（距离+评分排序）；**救护员不可** |
| POST | `/dispatch/orders/{id}/call` | 老人/家属/机构 | 向最近 N 名救护员发起呼叫，生成派单记录；**救护员不可** |
| GET | `/dispatch/mine` | 救护员 | 我的派单列表（含工单概要，`dispatch_id` 来源） |
| POST | `/dispatch/{dispatch_id}/accept` | 救护员 | 接单（工单转 accepted，通知家属） |
| POST | `/dispatch/{dispatch_id}/arrive` | 救护员 | 标记到达 |
| POST | `/dispatch/{dispatch_id}/finish` | 救护员 | 完成服务（累计接单数） |

> **`dispatch_id` 从哪来**：救护员**不需要**接收家属推送的 `order_id`。呼叫发生时服务端生成 `dispatch_record` 并写入 `dispatch_id`，救护员主动轮询 `GET /dispatch/mine` 获取自己被呼叫的记录，从响应里取 `dispatch_id` 与工单概要（`order_id`、地址、坐标），再用 `dispatch_id` 串起接单 → 到达 → 完成。

`GET /dispatch/mine` 响应示例：

```json
{
  "code": 0, "msg": "ok",
  "data": [
    {
      "dispatch_id": 42,
      "status": "dispatching",
      "created_at": "2026-12-04T15:30:00",
      "order": {
        "id": 7,
        "level": "L2",
        "address": "广州市天河区 xxx 路 12 号",
        "latitude": 23.13, "longitude": 113.26
      }
    }
  ]
}
```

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

> 接单后救护员可查看该工单详情（`GET /orders/{id}`），因为地址与坐标在其中。

### ⚠️ 待组会确认的派单问题

1. **`finish` 缺少状态校验**——`accept` / `arrive` 都有「当前状态是否匹配」的前置检查，**`finish` 完全没有**。后果：救护员可跳过接单直接把工单置为 FINISHED，且每调用一次 `finished_orders` 就 +1，同一个 `dispatch_id` 可无限刷。预期应加「必须已 ARRIVED 才能 finish」的状态校验。
2. **被拒单 / 超时的救护员无法再被呼叫同一工单**——`DispatchStatus` 已定义 `REJECTED` / `TIMEOUT`，但**没有任何接口能写入这两个状态**（`call` 中以 `order_id + rescuer_id` 已存在即跳过），因此实际效果是「一次呼叫后永久跳过」。预期应为「拒单/超时后冷却 N 分钟可再次呼叫」，且需要补充写入这两个状态的接口与超时标记机制。

## 5. 三方通知 `/notify`

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | `/notify/orders/{id}` | 登录 + 可查看该工单 | 触发通知：家属必达；`need_120=true` 或 L3 时包含 120 |
| GET | `/notify/orders/{id}` | 登录 + 可查看该工单 | 该工单的通知记录（留痕审计） |

> 骨架阶段通知仅落库（`success=false`，接口形态不变）；接入微信订阅消息 / 短信 / 语音外呼后按通道返回结果更新。
> ⚠️ 当前建单流程**不会自动调用**通知接口，需显式 `POST /notify/orders/{id}` 触发。（救护员接单时会自动写一条通知）

### ⚠️ 待组会确认的通知问题

1. **通知的接收人描述写死为"家属"**——代码中 `targets = [('家属', order.creator_id)]`，但 `creator_id` 可能是老人本人（老人自己建的工单），此时描述与实际不符。
2. **谁能发通知未做角色隔离**——接口用的是 `can_view_order`，因此**救护员（被呼叫过）也能触发通知**，**机构也能对任意工单发通知**。按业务语义，通知应主要由家属 / 机构发起，需明确白名单。
3. **通知只记库、不真发**——`success` 恒为 `false`，代码中有 TODO。需确定优先接入哪个通道（微信订阅消息 / 短信 / 语音外呼）。

## 6. 其他

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 服务健康检查（部署探针）。**不查数据库**，故 200 不代表表结构已就绪 |
| — | `flask --app run db upgrade` | 应用数据库迁移（**新成员必做**，否则业务接口报 `no such table`） |
| — | `flask --app run init-db` | 同上的快捷方式 |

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

> **500 的常见原因**：数据库表结构未初始化（`no such table`）。见 `README.md` 的「新成员第一次配置」。

## 8. 待议问题汇总（组会议程）

本文档各章节标注 ⚠️ 的问题汇总如下，供组会逐条决策：

| # | 所属章节 | 问题 | 优先级 |
| --- | --- | --- | --- |
| 1 | §0 权限模型 | 机构可见范围过大（能看全站工单） | 🔴 高 |
| 2 | §0 权限模型 | 机构注册无审核，注册即可获全站权限 | 🔴 高 |
| 3 | §0 权限模型 | 机构不能取消工单 | 🟠 中 |
| 4 | §4 派单 | `finish` 无状态校验（可跳过接单、无限刷单） | 🔴 高 |
| 5 | §4 派单 | 拒单/超时无法再次被呼叫，且无接口写入该状态 | 🟠 中 |
| 6 | §3 工单 | 缺少关键字搜索与分页 | 🟡 低 |
| 7 | §3 工单 | `elder_id` 未校验目标角色为老人 | 🟠 中 |
| 8 | §3 工单 | 建单失败码风格不统一（403 / 400 混用） | 🟡 低 |
| 9 | §5 通知 | 通知接收人描述写死为"家属" | 🟡 低 |
| 10 | §5 通知 | 谁能发通知未做角色隔离 | 🟠 中 |
| 11 | §5 通知 | 通知只落库不真发 | 🟡 低 |
| 12 | §1 认证 | 仅支持手机号登录，未支持邮箱 | 🟠 中 |
| 13 | §1 认证 | 令牌无登出、无主动失效机制 | 🟡 低 |
