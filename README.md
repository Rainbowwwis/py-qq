# 敲敲救 后端 - 快速启动

## 项目简介

「敲敲救」——基于多模态识别的 AI 应急响应与救护员调度平台。老人连敲三下即可触发求助，AI 收集信息并分级（L1 陪护 / L2 派就近救护员 / L3 同步 120），持证救护员按距离与评分就近接单，全程通知家属并留痕。

**当前进度（2026-12）**：后端骨架已完成——用户/家属绑定/救护员/工单/派单/通知六个模块、AI 分级服务、就近调度服务、20 个接口、55 个 pytest 用例全部通过。AI 分级暂用关键词规则，待接入 LLM/ASR。表结构由 Flask-Migrate 迁移脚本管理。

**文档**（`docs/` 目录）：

- [01 需求分析报告](docs/01-需求分析报告.md) —— 基于 141 份问卷的调研结论与功能映射
- [02 系统架构说明](docs/02-系统架构说明.md) —— 架构图、核心时序、技术选型
- [03 数据库设计](docs/03-数据库设计.md) —— ER 图与表设计
- [04 API 接口文档](docs/04-API接口文档.md) —— 全部接口的请求/响应示例

**本地开发（不用 Docker 跑测试）**：

```bash
pip install -r requirements-dev.txt
pytest -q        # 应显示 55 passed
```

---

## 数据库表结构管理（Flask-Migrate）

表结构一律由 `migrations/` 下的**迁移脚本**管理。**不要再用 `db.create_all()`**——它不会写 `alembic_version` 表，会让版本状态和实际表结构脱节。

### 新成员第一次配置

表结构在 `migrations/` 里，**clone 之后一定要应用一次迁移**，否则业务接口会报 `no such table`。

```bash
pip install -r requirements-dev.txt

# 用 Docker（表建在 MySQL 容器里）
docker compose up -d --build
docker compose exec web_dev python -m flask --app run db upgrade
docker compose exec web_test python -m flask --app run db upgrade

# 或不用 Docker（表建在本地 SQLite，必须先设 DATABASE_URL）
export DATABASE_URL="sqlite:///D:/你的路径/py-qq/instance/dev.db"   # Windows: set DATABASE_URL=...
flask --app run db upgrade        # 建表，等价于 flask init-db
```

> 忘了这步的症状：`/health` 正常返回 200，但一调业务接口就是 500 + `no such table: user`。
>
> 完整上手流程（含没装 Docker 的路线）见下方「团队成员首次上手」。

### 标准流程：改了 `app/models/*.py` 之后

```bash
# 1. 生成迁移脚本
flask --app run db migrate -m "描述这次改了什么"

# 2. 人工 review 脚本（必做！重点看 drop_ 开头的行）
#    文件位置：migrations/versions/xxxxxxxxxxxx_描述.py

# 3. 应用到当前数据库
flask --app run db upgrade

# 4. 把迁移脚本一起提交（migrations/ 必须入库，不能加进 .gitignore）
git add migrations/ && git commit -m "feat: ..."
```

### 常用命令

| 命令 | 作用 |
|---|---|
| `flask --app run db init` | 生成 `migrations/` 目录（只在项目初始化时执行一次） |
| `flask --app run db migrate -m "说明"` | 对比模型与数据库，生成迁移脚本 |
| `flask --app run db upgrade` | 把未应用的迁移应用到数据库 |
| `flask --app run db downgrade` | 回滚一个版本 |
| `flask --app run db current` | 查看当前数据库处于哪个版本 |
| `flask --app run db history` | 查看所有迁移的历史 |
| `flask --app run db check` | 校验数据库结构与模型是否一致 |
| `flask --app run init-db` | 快捷方式，等价于 `db upgrade` |

### 团队约定（请务必遵守）

1. **迁移脚本必须入库**。`migrations/` 目录要跟着代码一起提交，别人才能同步表结构。新人 clone 下来只需跑一次 `flask --app run db upgrade`。
2. **每次 `db migrate` 后必须人工 review**。Alembic 把"改字段名"识别成"删旧列 + 加新列"，脚本里会出现 `drop_column`，**数据会丢**。确认没问题再 `db upgrade`。
3. **不要用 `db.create_all()`**。它和 `db upgrade` 不能混用，改表一律走迁移。
4. **改表前先备份**。迁移是单向的，`downgrade` 的反向代码 Alembic 不保证在 MySQL 上正确，尤其是涉及数据转换的迁移。
   ```bash
   mysqldump -h127.0.0.1 -uroot -p qiaoqiao_dev > backup.sql
   ```
5. **以 MySQL 为准验证**。本地用 SQLite 方便，但 SQLite 的类型推断比 MySQL 宽松。迁移脚本最终必须能在 MySQL 上跑通（项目已开启 `render_as_batch`，同一份脚本两边都能执行）。
6. **并行分支出现版本分叉**时，用 `flask --app run db merge -m "说明"` 合并两条迁移线。
7. **改了 `requirements.txt` 要重建镜像**。Docker 环境下先 `docker compose up -d --build`，再执行迁移：
   ```bash
   docker compose exec web_dev python -m flask --app run db upgrade
   ```

---

## 团队成员首次上手

**先克隆仓库**：

```bash
git clone https://github.com/Rainbowwwis/py-qq.git
cd py-qq
```

### 路线选择：先看你有没有 Docker Desktop

| 你的情况 | 走哪条路线 |
| --- | --- |
| 装了 Docker Desktop | **路线 A**（下方「第一步~第四步」），环境最接近生产，有 MySQL |
| **没装 / 装不上 Docker** | **路线 B**（文末「没装 Docker 的同学看这里」），用 SQLite，功能完全一样 |

> 两条路线跑的是**同一份代码、同一套迁移脚本**，接口行为一致，只是数据库不同。

### 无论走哪条路线，都先做这三步

虽然代码在 Docker 里跑，但为了大家在 VS Code 里写代码时**不报错、有提示**，拉取代码后必须执行以下三步：

1.  **打开终端，进入项目根目录**
2.  **创建并激活本地虚拟环境**：
    ```bash
    python -m venv .venv
    .venv\Scripts\activate  # Windows系统
    ```
3.  **安装 Python 依赖**：
    ```bash
    pip install -r requirements.txt
    ```
4.  **让 VS Code 选中这个虚拟环境**：按 `Ctrl+Shift+P`，输入 `Python: Select Interpreter`，选择带 `.venv` 的那个路径。

### 以下是路线 A：装了 Docker Desktop 的同学


**准备工作结束！随后正片开始~**
欢迎加入后端开发！请按照以下三步操作，即可在本地跑通开发环境。

## 第一步：配置 Docker 镜像加速

打开 Docker Desktop -> 右上角齿轮 **Settings** -> 左侧选择 **Docker Engine**。
在右侧的 JSON 配置中，找到最后的 `"experimental": false`，在它下面加上逗号并插入 `"registry-mirrors"` 字段，修改后如下所示：

```json
{
  "builder": {
    "gc": {
      "defaultKeepStorage": "20GB",
      "enabled": true
    }
  },
  "experimental": false,
  "registry-mirrors": [
    "https://docker.xuanyuan.me",
    "https://docker.1ms.run",
    "https://docker.m.daocloud.io"
  ]
}
```

修改完成后，点击右下角的 **Apply & Restart**，等待 Docker Desktop 重启（右下角小鲸鱼图标不再闪烁，变成静止状态）。

## 第二步：启动后端容器

在终端中进入项目根目录（确保该目录下有 `docker-compose.yml` 文件），执行以下命令一键构建并后台启动：

```bash
docker compose up -d --build
```

> **提示**：首次构建可能需要几分钟。看到终端打印出全屏绿色的 `✔`，且没有红色的 `ERROR` 报错，就说明容器已成功启动。

## 第三步：初始化数据库表结构（⚠️ 不能跳过）

表结构由 `migrations/` 下的迁移脚本管理。**容器启动时不会自动建表**，数据库是空的，必须手动应用迁移：

```bash
docker compose exec web_dev python -m flask --app run db upgrade
docker compose exec web_test python -m flask --app run db upgrade
```

> **为什么必须做**：不执行这步，`/health` 会正常返回（它不查数据库），但任何业务接口都会报
> `no such table: user` 并返回 **500**。这是新成员最常见的第一个坑。

> **为什么放在启动之后**：`docker compose exec` 只能进入**已在运行**的容器。若在 `docker compose up`
> 之前执行，会报 `service "web_dev" is not running`。

## 第四步：测试是否跑通

容器启动完成后，打开浏览器，分别访问以下两个地址：

- **开发环境测试**： [http://127.0.0.1:5000/health](http://127.0.0.1:5000/health)
- **测试环境测试**： [http://127.0.0.1:5001/health](http://127.0.0.1:5001/health)

> **检验标准**：如果浏览器页面返回类似 `{"code": 0, "msg": "ok", "env": "development"}` 的 JSON 数据，说明服务已启动。

**建议再做一次真实业务验证**（能确认表结构确实建好了）：

```bash
curl -X POST http://127.0.0.1:5000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"phone":"13800000001","password":"test123456","role":"elder","name":"测试老人"}'
```

返回 `{"code": 0, ...}` 即表示数据库已就绪。若返回 `code: 500`，多半是第三步的迁移没执行。

---

## 路线 B：没装 Docker 的同学看这里

用 **SQLite**（Python 自带的文件型数据库，零安装），不需要 MySQL、不需要 Docker，接口行为与路线 A 完全一致。

### B-1. 建库并启动

**PowerShell**（Windows 11 / VS Code 默认终端）：

```powershell
# 1. 建表（把库文件放在项目内的 instance/ 目录，路径换成你自己的）
$env:DATABASE_URL = "sqlite:///D:/你的路径/py-qq/instance/dev.db"
flask --app run db upgrade

# 2. 启动服务
python run.py
```

**CMD**（命令提示符，注意 `set` 只在当前窗口有效，需和后续命令在同一个窗口执行）：

```bat
set DATABASE_URL=sqlite:///D:/你的路径/py-qq/instance/dev.db
flask --app run db upgrade
python run.py
```

**macOS / Linux**：

```bash
export DATABASE_URL="sqlite:////绝对路径/py-qq/instance/dev.db"
flask --app run db upgrade
python run.py
```

> `DATABASE_URL` **必须设置**。不设的话会连 `db_dev` 这个 Docker 内部主机名，
> 在没装 Docker 的电脑上会报 `Can't connect to MySQL server on 'db_dev'`。
>
> 注意 SQLite 路径的写法：Windows 用 `sqlite:///D:/...`（三个斜杠、单盘符），
> macOS/Linux 用 `sqlite:////绝对路径/...`（**四个**斜杠）。

### B-2. 验证

浏览器打开 [http://127.0.0.1:5000/health](http://127.0.0.1:5000/health)，看到 `{"code":0,...}` 即成功。

再跑一次真实注册确认表结构就绪：

```bash
curl -X POST http://127.0.0.1:5000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"phone":"13800000001","password":"test123456","role":"elder","name":"测试老人"}'
```

返回 `{"code": 0, ...}` 即数据库已就绪。

### B-3. 跑测试（最省事的一步）

测试用**内存数据库**，既不需要 Docker 也不需要 MySQL，**不需要设 `DATABASE_URL`**：

```bash
pip install -r requirements-dev.txt
pytest -q        # 应显示 55 passed
```

### 路线 A / B 的差异

| | 路线 A（Docker） | 路线 B（SQLite） |
| --- | --- | --- |
| 数据库 | MySQL 8.0 容器 | SQLite 文件（`instance/dev.db`） |
| 需要装 | Docker Desktop | 什么都不用装 |
| 端口 | 5000（dev）/ 5001（test） | 5000 |
| 与生产一致 | ✅ 完全一致 | ⚠️ 迁移脚本两边通用，但 MySQL 才是最终验证基准 |
| 数据位置 | Docker volume | 项目内 `instance/dev.db`（删掉即重置） |

> **重要**：迁移脚本已开启 `render_as_batch`，**同一份脚本 SQLite 和 MySQL 都能执行**。
> 但最终提交前，**务必在 MySQL 上也跑一遍** `db upgrade` 验证。

### 常见问题

| 症状 | 原因 | 解决 |
| --- | --- | --- |
| `/health` 正常，但业务接口 500 + `no such table` | 没跑迁移 | 执行 `flask --app run db upgrade` |
| `Can't connect to MySQL server on 'db_dev'` | 没设 `DATABASE_URL`，走了 Docker 内部主机名 | 按 B-1 设置 `DATABASE_URL` 指向 SQLite |
| `no such table` 但迁移已执行 | 迁移建到了另一个库 | 检查 `DATABASE_URL` 与迁移时是否一致 |
| 端口 5000 被占用 | 上一个进程没关 | 换端口：设置 `PORT` 后用 `flask --app run run -p 5050` |
