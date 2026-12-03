# 登录与角色权限（学生 / 管理员）设计方案

> 日期：2026-10-13
> 状态：待评审
> 目标：为 course-rag-agent 增加登录能力，区分「学生」与「管理员」两种角色，
> 让资料库管理与数据统计成为管理员专属功能，会话归属到个人。

## 1. 需求范围

### 已确认的决策

| 决策点 | 选择 | 理由 |
|---|---|---|
| 账号来源 | 学生自助注册 + 预置管理员 | 学生走真实注册流程，管理员由启动逻辑预置，不开放管理员注册 |
| 隔离粒度 | 功能权限 + 会话归属 | 所有登录用户都能对全部课程提问；管理功能仅管理员；会话只对本人可见 |
| 登录态 | JWT + HttpOnly Cookie | JS 读不到 token，防 XSS 窃取；前端通过 `/api/auth/me` 获取当前用户 |

### 明确不做（YAGNI）

- **不开放管理员注册**，也不做「邀请码升级角色」
- **不做选课/课程分配**：所有登录用户可对全部课程提问（后续如有需要再加一张关联表）
- **不做修改密码 / 找回密码 / 记住我**：课程设计规模内不必要
- **不引入 Alembic**：项目既有的 `create_all` + 轻量列检查足够（见 §3.4）
- **不做刷新令牌/踢下线**：JWT 到期即失效，无服务端会话表

## 2. 角色与权限矩阵

| 功能 | 未登录 | 学生 | 管理员 |
|---|---|---|---|
| 注册 / 登录 | ✅ | — | — |
| `GET /api/auth/me` | ❌ | ✅ | ✅ |
| 退出登录 | ❌ | ✅ | ✅ |
| 问答 `POST /api/chat/stream`、`POST /api/chat` | ❌ | ✅ | ✅ |
| 课程列表 `GET /api/courses` | ❌ | ✅ | ✅ |
| 课程下的资料列表 `GET /api/courses/{id}/documents` | ❌ | ✅ | ✅ |
| 会话列表 / 历史消息 / 删除会话 | ❌ | ✅ 仅本人 | ✅ 仅本人 |
| 新建课程 `POST /api/courses` | ❌ | ❌ 403 | ✅ |
| 上传资料 / 删除 / 重建索引 / 查看切块 | ❌ | ❌ 403 | ✅ |
| 数据统计 `GET /api/stats` | ❌ | ❌ 403 | ✅ |
| 健康检查 `GET /api/health` | ✅ | ✅ | ✅ |

设计要点：

- **课程与资料读接口对登录用户开放**——学生要在问答页选课程、看资料名。
- **管理员不拥有「看所有人的会话」的权限**：会话是私域，去掉这个例外可以少一类越权。
- 未登录访问受保护接口返回 `UNAUTHORIZED`；角色不足返回 `FORBIDDEN`。两者都用现有
  `BizException` 机制（HTTP 状态码仍为 200，与项目既有约定一致）。

## 3. 后端设计

### 3.1 数据模型

```
User
  id            主键
  username      用户名，唯一索引
  password_hash bcrypt 哈希（60 字符，留 128 余量）
  role          student | admin
  display_name  显示名，注册时可选填，默认取 username
  created_at

ChatSession
  + user_id     外键 → users.id，可空（存量数据），索引
```

`User` 放在 `app/db/models.py`（与既有四张表同文件，保持单文件模型的现状）；
`ChatSession` 增加 `user_id` 字段与关系。

### 3.2 密码与令牌

- **密码哈希用 `bcrypt` 库直接调用**，不引入 `passlib`。
  理由：passlib 自 2020 年停更，1.7.4 读取 `bcrypt.__about__.__version__` 报错（该属性在
  bcrypt 4.1+ 已移除），与项目已装的 **bcrypt 5.0.0** 不兼容。直接调 `bcrypt.hashpw` /
  `bcrypt.checkpw` 只有两行，没有引入 passlib 的必要。
- **密码长度约束**：注册时下限 6 位、上限 **72 字节**（bcrypt 的固有上限）。上限必须
  显式校验并返回 `VALIDATION_ERROR`，**不能静默截断**——否则两个前 72 字节相同的密码
  会互相通过。登录时只校验 72 字节上限（老密码不应因规则变化而登不进）。
- **JWT 用 `PyJWT`**（新增依赖，`python-jose` 已停止维护且有已知漏洞）。
  算法 HS256，payload 只放 `sub`(user_id)、`role`、`exp`。
  密钥 `JWT_SECRET_KEY`、有效期 `JWT_EXPIRE_MINUTES`（默认 7 天）走 `.env`。
- **Cookie 属性**：`httponly=True`、`samesite="lax"`、`secure=False`（本机 http 开发），
  `path="/"`。生产部署需改 `secure=True`，在 `.env.example` 与 README 中注明。
- **CSRF**：`SameSite=Lax` 已阻止跨站携带 Cookie 的写请求；且所有写接口只接受 JSON body
  （不是表单编码），跨站表单无法构造。当前规模下不再额外加 CSRF token。

### 3.3 认证与授权依赖

新增 `app/core/security.py`（纯函数：哈希 / 校验 / 签发 / 解析）与
`app/api/deps.py`（FastAPI 依赖）：

| 依赖 | 行为 |
|---|---|
| `get_current_user` | 从 Cookie 取 token → 解析 → 查 `User`；任何环节失败抛 `BizException(UNAUTHORIZED, "登录已过期，请重新登录")` |
| `require_admin` | 在 `get_current_user` 基础上校验 `role == "admin"`，否则 `FORBIDDEN` |

需要加密的路由通过 `dependencies=[Depends(get_current_user)]` 声明；需要管理员权限的
用 `require_admin`。**改造现有 5 个路由文件**：`courses.py`（写操作）、`documents.py`
（全部）、`stats.py`（全部）、`sessions.py`（全部，并加归属过滤）、`chat.py`（全部，并绑定用户）。

### 3.4 存量数据库的迁移问题（关键）

`init_db()` 用的是 `Base.metadata.create_all(bind=engine)`，**它只建缺失的表，不会给已存在的
表加新列**。直接加 `user_id` 字段后，本机已有的 `backend/data/app.db` 里 `chat_sessions`
没有该列，一跑就报 `no such column: chat_sessions.user_id`。

处理方式：在 `init_db()` 之后加一个 `_ensure_columns()` 轻量迁移——
用 `PRAGMA table_info(chat_sessions)` 检查 `user_id` 是否存在，不存在则
`ALTER TABLE chat_sessions ADD COLUMN user_id INTEGER`（SQLite 支持加列）。
只针对这一处，不写通用迁移框架。

存量会话的 `user_id` 保持 NULL：它们不属于任何用户，因此在会话列表里
对所有人不可见（按 `user_id` 过滤时 NULL 不匹配）。这是可接受的——演示数据可以重新提问生成。
**不做**「把存量会话归给管理员」的自动归属，避免管理员登录后看到一堆陌生会话。

### 3.5 接口清单

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/auth/register` | 学生注册，成功后**直接置登录态**（写 Cookie），返回用户信息 |
| POST | `/api/auth/login` | 登录，写 Cookie |
| POST | `/api/auth/logout` | 清除 Cookie（`delete_cookie`） |
| GET | `/api/auth/me` | 返回当前用户；未登录返回 `UNAUTHORIZED`（前端据此判断登录态） |

新增错误码：`USERNAME_TAKEN`（用户名已被占用）、`INVALID_CREDENTIALS`
（用户名或密码错误——**不区分哪个错**，避免用户名枚举）、`UNAUTHORIZED`、`FORBIDDEN`。

### 3.6 预置管理员

`main.py` 的 lifespan 中，`init_db()` 后调用 `ensure_admin()`：

- 若已存在 `role == "admin"` 的用户 → 什么都不做
- 否则用 `.env` 的 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 创建，并 `logger.warning`
  打印「已创建默认管理员账号 xxx，请尽快修改密码」
- `.env.example` 给出默认值 `admin` / `admin123`，并注明演示用

这样答辩现场首次启动即可用，不需要手工建库。

### 3.7 会话归属改造

- `_ensure_session()`（chat.py）：先按 `(id, user_id)` 查；未命中就**新建**（保持现有
  「前端传本地临时 id / 竞态时不报错」的健壮性），新会话写入当前 `user_id`
- `GET /api/sessions`：`WHERE user_id = 当前用户`，排序逻辑不变
- `GET /api/sessions/{id}/messages`、`DELETE /api/sessions/{id}`：先查归属，不属于本人
  一律返回 `SESSION_NOT_FOUND`（**不返回 403**，避免泄露「该会话存在」）

## 4. 前端设计

### 4.1 状态与请求

- 新增 `stores/user.ts`：`currentUser`、`isAdmin`、`isLoggedIn`、`login()`、`register()`、
  `logout()`、`fetchMe()`
- `api/http.ts` 增加 `withCredentials: true`；响应拦截器识别 `error.code === 'UNAUTHORIZED'`
  时清空用户状态并跳 `/login`（避免每个页面各写一遍）
- 新增 `api/auth.ts`；`types/api.ts` 增加 `User` 类型

### 4.2 页面与路由

- 新增 `views/LoginView.vue`：卡片式居中布局，登录/注册用 `el-tabs` 或顶部切换，
  注册表单含用户名、密码、确认密码、显示名（可选）。沿用已有的 DeepSeek 蓝主题
- **登录页不显示左侧导航**：`App.vue` 根据 `route.meta.layout === 'blank'` 决定是否渲染
  `el-aside`（比新建一套 layout 组件更轻）
- 路由守卫（`router/index.ts` 的 `beforeEach`）：
  - `meta.requiresAuth`（除了 `/login` 全部）且未登录 → 跳 `/login`
  - `meta.requiresAdmin`（`/library`、`/stats`）且非管理员 → 跳 `/chat` 并提示「需要管理员权限」
  - 已登录访问 `/login` → 跳 `/chat`
- **登录态恢复时机**：在路由守卫中首次导航时 `await fetchMe()`（`stores/user.ts` 内用
  `initialized` 标记保证只执行一次），失败视为未登录。不在 `main.ts` 里 await，
  避免首次渲染被网络请求阻塞。

### 4.3 导航与视觉区分

- `App.vue` 菜单按角色过滤：学生只显示「智能问答」，管理员显示三项
- 侧栏底部增加用户区：显示 `display_name` + 角色 `el-tag`（学生 / 管理员）+ 退出按钮
- 学生登录后不再有进入管理页面的入口；即使手敲 URL 也被守卫拦下

## 5. 测试设计

### 5.1 新增测试

`tests/test_auth.py`：
- 注册成功 / 用户名重复 / 用户名或密码为空 / 超长密码（> 72 字节）被拒
- 登录成功 / 密码错误 / 用户名不存在——两者返回**同一个**错误码
- `/api/auth/me` 未登录 → `UNAUTHORIZED`；登录后返回正确角色
- 退出登录后 Cookie 失效

`tests/test_permissions.py`：
- 未登录访问 5 个受保护路由 → `UNAUTHORIZED`
- 学生访问管理接口（建课程 / 上传 / 删除资料 / 统计）→ `FORBIDDEN`
- 学生访问课程列表、资料列表 → 允许

`tests/test_sessions.py` 补充：
- 用户 A 看不到用户 B 的会话（列表为空）
- 用户 A 读 / 删 B 的会话 → `SESSION_NOT_FOUND`
- A 的问答新建的会话，`user_id` 正确写入

### 5.2 既有测试的适配（工作量主要在这里）

现有 87 个测试中，凡是要经过 API 的（sessions 8 个、stats 3 个、部分 courses/documents）
都会因为「未登录」而失败。方案：在 `tests/conftest.py` 增加夹具

- `admin_client` — 注册/预置管理员并登录，TestClient 自动保留 Cookie
- `student_client` — 同上，学生角色
- `login_as(username, role)` 工厂夹具，供多用户隔离测试使用

保持 `_reset_db` 的 autouse 清库不变，每次用例都是全新库，预置管理员会在
lifespan 中重新创建。

### 5.3 端到端

Playwright 走一遍：注册 → 自动进入问答页（侧栏只显示「智能问答」）→ 提问成功 →
手敲 `/stats` 被拦回 → 退出 → 管理员登录（侧栏三项齐全）→ 统计页可访问 →
资料库可上传 → 控制台零错误。

## 6. 依赖与配置变更

| 项 | 变更 |
|---|---|
| `requirements.txt` | 新增 `PyJWT>=2.9`；`bcrypt>=4.0` 由「传递依赖」改为**显式声明** |
| `.env.example` | 新增 `JWT_SECRET_KEY`、`JWT_EXPIRE_MINUTES=10080`、`ADMIN_USERNAME=admin`、`ADMIN_PASSWORD=admin123` |
| `config.py` | 新增对应 4 个配置项（`jwt_secret_key` 默认空——为空时启动打警告并禁用登录？见下） |
| 本机 `backend/.env` | **需要写入真实密钥，属红线操作，实施前单独向用户确认** |

`JWT_SECRET_KEY` 为空的处理：不阻断启动（保持项目「没配密钥也能跑 /api/health」的现状），
但在 lifespan 打印明确警告，且登录接口返回 `INTERNAL_ERROR` 提示「未配置 JWT 密钥」。
开发环境为方便可直接用默认值，生产必须显式配置——在 `.env.example` 注释里写明。

## 7. 实施顺序

1. **数据模型与安全基础**：`User` 表、`ChatSession.user_id`、`_ensure_columns()`、
   `core/security.py`（哈希 + JWT）、`config.py` 新配置项 —— 附单元测试
2. **认证接口**：`api/routes/auth.py` + `schemas/auth.py` + `ensure_admin()` —— 附 `test_auth.py`
3. **权限依赖与路由改造**：`api/deps.py` + 5 个路由文件的鉴权与归属过滤 —— 附 `test_permissions.py`
4. **既有测试适配**：conftest 夹具 + 修复受影响用例，回到全绿
5. **前端**：`stores/user.ts`、`api/auth.ts`、`LoginView.vue`、路由守卫、`App.vue` 改造
6. **文档与端到端**：README / architecture.md（鉴权链路、事件协议不变）/ PROGRESS.md /
   defense_script.md 补登录相关问答，Playwright 全流程验证

每步结束跑 `pytest` + `ruff` + `vue-tsc`，前三步为后端、第 5 步为前端，第 6 步跑全量。

## 8. 风险与已知边界

| 风险 | 说明与应对 |
|---|---|
| 存量 db 缺列 | 已用 `_ensure_columns()` 处理；实施时在**真实开发库**上验证一次启动不报错 |
| Cookie 在跨域部署下失效 | 本地经 Vite 代理同源，无此问题；若将来前后端分域名部署需同时改 `SameSite=None; Secure` 与 CORS 白名单，README 注明 |
| 密码强度 | 只做长度下限（6 位）与 72 字节上限，不做复杂度校验——课程设计规模内合理 |
| JWT 无法主动失效 | 已明确不做踢下线；退出登录只清客户端 Cookie，token 在有效期内理论上仍可用（无状态 JWT 的固有特性，答辩时可主动说明） |
| 前端守卫可被绕过 | 授权判定全部在后端，前端守卫只负责体验；权限矩阵测试覆盖后端 |

## 9. 验收标准

- 87 个既有测试全部恢复通过，新增 auth / permissions / 会话隔离测试通过
- `ruff check` 与 `vue-tsc` 无错误
- 学生账号无法通过任何方式（界面或直接调接口）访问管理接口
- 两个学生账号之间互相看不到对方会话
- 首次启动自动创建管理员，`.env` 未配 JWT 密钥时给出明确警告
- Playwright 端到端全流程通过，控制台零错误
