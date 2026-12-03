# 系统架构与核心技术说明

> 答辩用技术文档：架构总览、两条核心链路、LangGraph 状态机、SSE 协议与防编造设计。
> 状态机图由代码导出（`scripts/ask.py --graph`），与实现同源。

## 1. 总体架构

```
┌───────────────────────────── 浏览器 (localhost:5173) ──────────────────────────────┐
│ 登录 / 注册                                                                        │
│ 智能问答（流式渲染 + 来源卡片 + 会话侧栏）                                         │
│ 资料库管理（上传/列表/删除/重建索引 + 状态轮询）                                   │
│ 数据统计（总览卡片 + 分组表格）      —— 后两项仅管理员可见                         │
└──────────┬──────────────────────────────────────────────────────┬──────────────────┘
          │ HTTP/JSON（统一 {success,data,error}）                │ SSE（POST /api/chat/stream）
          │ 请求携带 HttpOnly Cookie（JWT）                       │
┌─────────▼──────────────────────── FastAPI (localhost:8000) ────────────────────────┐
│                                                                                    │
│ 鉴权依赖层   get_current_user：解 Cookie 中的 JWT → 查 User，失败返回 UNAUTHORIZED │
│              require_admin：在其之上校验 role == admin，不足返回 FORBIDDEN         │
├────────────────────────────────────────────────────────────────────────────────────┤
│ API 路由层   auth / courses / documents / sessions / stats                         │
│              chat（SSE 主链路）                                                    │
├────────────────────────────────────────────────────────────────────────────────────┤
│ RAG Agent    route → rewrite → retrieve → grade → generate / degrade               │
│ （LangGraph）每次请求独立 State，节点是纯函数，无状态可水平扩展                    │
├────────────────────────────────────────────────────────────────────────────────────┤
│ 服务层       文档解析 registry  |  入库流水线 ingest  |  中文切块 splitter         │
│              向量库 Chroma 门面  |  模型工厂 llm                                   │
│                                                                                    │
└────────────────────────────────────────────────────────────────────────────────────┘
  SQLite(app.db)          用户 / 课程 / 资料 / 会话 / 消息
  ChromaDB(data/chroma)   1024 维向量（cosine），本地持久化
  DeepSeek 对话模型        OpenAI 兼容，模型名与端点走 .env 配置
  硅基流动 BAAI/bge-m3     embedding 模型（DeepSeek 官方无 embedding 接口）
```

**设计要点**

- 单机部署，无 Docker/Redis/消息队列；两条命令启动前后端
- Agent 图在进程内编译一次、全局复用；节点是纯函数，每次请求的 State 独立传入（无状态可水平扩展）
- 历史对话不靠 LangGraph checkpointer，SQLite 是唯一事实源（重启不丢、前端可恢复）
- 所有外部依赖（模型名/端点/阈值）走 `.env`，更换服务商不改代码

## 2. 认证与权限

### 登录链路

```mermaid
sequenceDiagram
    participant U as 浏览器
    participant A as FastAPI
    participant D as SQLite
    participant C as HttpOnly Cookie

    U->>A: POST /api/auth/login {username, password}
    A->>D: 按 username 查 User
    D-->>A: password_hash（或空）
    A->>A: bcrypt.checkpw 校验
    Note over A: 用户不存在与密码错误返回同一个错误码，避免枚举用户名
    A->>A: 签发 JWT（sub=user_id, role, exp）
    A-->>C: Set-Cookie: access_token=...（HttpOnly / SameSite=Lax）
    U->>A: 后续请求（浏览器自动带 Cookie）
    A->>A: 依赖 get_current_user 解 token → 查 User
    Note over A: 解析失败或用户已删除 → UNAUTHORIZED；角色不足 → FORBIDDEN
```

要点：

- **密码**：bcrypt 加盐哈希（`security.py`），明文不落库、不入日志；超过 72 字节直接拒绝（bcrypt 截断上限）
- **令牌**：JWT 由 PyJWT 签发，签名密钥 `JWT_SECRET_KEY` 来自 `.env`，默认 7 天有效
- **鉴权落点**：路由上用 `Depends(get_current_user)` / `Depends(require_admin)` 声明，业务代码不出现权限判断
- **会话归属**：`ChatSession.user_id` 外键；查询一律带 `user_id` 条件，越权访问返回
  `SESSION_NOT_FOUND` 而非 `FORBIDDEN`——不泄露「这个会话存在」这一信息本身

### 权限矩阵

| 功能 | 未登录 | 学生 | 管理员 |
|---|---|---|---|
| 注册 / 登录 | ✅ | — | — |
| 健康检查 `GET /api/health` | ✅ | ✅ | ✅ |
| `GET /api/auth/me`、退出登录 | ❌ | ✅ | ✅ |
| 问答 `POST /api/chat/stream`、`POST /api/chat` | ❌ | ✅ | ✅ |
| 课程列表 `GET /api/courses` | ❌ | ✅ | ✅ |
| 课程下的资料列表 `GET /api/courses/{id}/documents` | ❌ | ✅ | ✅ |
| 会话列表 / 历史消息 / 删除会话 | ❌ | ✅ 仅本人 | ✅ 仅本人 |
| 新建课程 `POST /api/courses` | ❌ | ❌ 403 | ✅ |
| 上传资料 / 删除 / 重建索引 / 查看切块 | ❌ | ❌ 403 | ✅ |
| 数据统计 `GET /api/stats` | ❌ | ❌ 403 | ✅ |

设计取舍：

- **课程与资料读接口对登录用户开放**：学生要在问答页选课程、看资料名；写操作才是管理员的边界
- **管理员不能看别人的会话**：会话是私域，去掉这个例外可以少一类越权；管理员能干的事都通过管理接口表达
- **两条错误边界**：未登录一律 `UNAUTHORIZED`，角色不足一律 `FORBIDDEN`，都走既有 `BizException`
  机制（HTTP 状态码仍为 200，与项目「业务错误不占用 HTTP 语义」的约定一致）

### 三个值得说明的取舍

**1. 为什么 token 放 HttpOnly Cookie 而不是 localStorage？**
localStorage 里的 token 能被任意 JS 读取，一旦有 XSS 就会被直接偷走；HttpOnly Cookie 读不到，
配合 `SameSite=Lax` 还能挡住跨站写请求。代价是需要处理 CSRF 面——本项目按课程规模权衡，
用 `SameSite=Lax` 覆盖（跨站 POST 不携带 Cookie），未引入 CSRF token。

**2. 为什么直接用 bcrypt 而不是 passlib？**
passlib 自 2020 年停更，与当前 bcrypt 5.x 不兼容（启动时读取已被移除的 `bcrypt.__about__.__version__`
会直接报错）。本项目只需要「哈希」和「校验」两个函数，直接调用 bcrypt 一共 4 行代码，
引入一个停更的中间层不划算。

**3. 登录之后能强制下线吗？——不能，这是无状态方案的固有代价**
JWT 自包含，服务端不保存会话表，因此「退出登录」只是清除浏览器端 Cookie，
被复制走的 token 在有效期内理论上仍然可用。要做到真正踢下线，得改成服务端会话表
（每次请求查库 + 支持删除），本项目 7 天有效期 + 课程场景下不值得，如实说明边界。

### 前端守卫与后端鉴权的关系

路由守卫（`router/index.ts`）负责三件事：未登录跳登录页、已登录访问登录页时回问答页、
角色不足时拦截管理员页面并提示。**它只是体验优化，不是安全边界**——前端代码用户可见可改，
守卫也能被绕过。真正的判定点在后端依赖上：前端把菜单藏起来，直接调接口照样返回 `FORBIDDEN`。
这一点在答辩演示里可以直接用 curl 证明。

## 3. 入库链路（资料 → 向量库）

```mermaid
sequenceDiagram
    participant U as 浏览器
    participant A as FastAPI
    participant B as 后台任务
    participant P as 解析器
    participant S as 切块器
    participant E as Embedding
    participant C as ChromaDB

    U->>A: POST /courses/{id}/documents（多文件）
    A->>A: 整体校验（格式/大小，任一不合格整批拒绝）
    A->>A: uuid 落盘 + 插行 status=parsing
    A-->>U: 立即返回（状态 parsing）
    A->>B: 派发后台任务
    B->>P: 按扩展名分发（pdf/pptx/docx）
    P-->>B: ParsedBlock 列表（text + 页码/幻灯片/章节定位）
    B->>S: 中文递归切块（chunk=500, overlap=80，不跨页）
    S-->>B: Chunk（chroma_id=doc{id}-chunk{n}）
    B->>E: 批量向量化（BAAI/bge-m3）
    E-->>B: 1024 维向量
    B->>C: 写入（元数据：course_id/document_id/location/section）
    B->>A: 回写 status=indexed + chunk_count
    Note over B,C: 任一步失败 → status=failed + 中文原因，清理已写入的部分向量
```

- 前端上传后每 2 秒轮询列表，实时看到 parsing → indexed / failed 流转
- 失败原因（如「疑似扫描版 PDF，暂不支持」）直接显示在表格 tooltip
- 「删除资料」按 **先删向量再删记录** 的顺序执行：向量库出错时记录还在，可重试

## 4. 问答链路（LangGraph 状态机，答辩核心）

```mermaid
graph TD;
    START([开始]) --> route[① route 意图路由]
    route -.课程问题.-> rewrite[② rewrite query 改写]
    route -.闲聊/无关.-> chat[② chat 闲聊应答]
    rewrite --> retrieve[③ retrieve 向量检索]
    retrieve --> grade[④ grade 相关性判断]
    grade -.有相关.-> generate[⑤ generate 流式生成]
    grade -.全不相关且未超重试.-> rewrite
    grade -.重试耗尽.-> degrade[⑤ degrade 降级话术]
    chat --> END([结束])
    generate --> END
    degrade --> END
```

各节点职责与失败策略：

| 节点 | 职责 | 失败策略 |
|---|---|---|
| ① route | 用 `bind_tools` 判断问题是否涉及课程资料（有 tool_call = 需检索） | 路由调用失败 → 默认走检索（宁可检索也不闲聊答偏） |
| ② rewrite | **规则门**：仅当存在历史且（含指代词 / 问题过短 / 重试中）才调 LLM，结合最近 8 条历史补全指代（「它有什么限制？」→「聚簇索引有哪些限制？」） | 改写失败 → 用原问题检索 |
| ③ retrieve | Chroma 余弦检索，按 course_id 过滤，分数阈值 0.55，取 top 6 | 检索异常 → 按分数过滤兜底 |
| ④ grade | LLM 逐条判断候选块与问题的相关性，输出「1,3」或「0」 | 判断失败 → 回退分数过滤 |
| ⑤ generate | 只依据给定资料流式作答，引用处标注 [1][2] | 流中断 → 已生成部分照常落库 |
| ⑤ degrade | 固定话术：「资料库中未查询到相关资料」+ 建议（**不经过模型，杜绝编造**） | — |

重试机制：grade 全不相关时回到 rewrite 换表述重查（最多 2 次），仍无结果才降级——平衡召回率与响应时间。

## 5. SSE 流式协议

`POST /api/chat/stream`（EventSource 不支持 POST，前端用 fetch + ReadableStream 解析）：

| 顺序 | 事件 | 数据 | 说明 |
|---|---|---|---|
| 1 | `status` | `{label}` | Agent 节点状态：「正在理解问题…」「正在检索课程资料…」等 |
| 2 | `sources` | `{items, session_id}` | 相关性判断一完成就发出，**永远先于第一个 token** |
| 3 | `thinking` × N | `{content}` | 模型推理过程增量（思考模式开启时，先于正文；前端放可折叠区块） |
| 4 | `token` × N | `{content}` | 回答增量（generate / chat / degrade 三个出口统一走这里） |
| 5 | `done` | `{session_id, message_id, sources, related_questions}` | 按引用过滤后的最终来源 + 相似问题推荐 |
| — | `error` | `{code, message}` | 任何失败（流中不抛异常，客户端只会看到 error 事件） |

实现：`graph.astream(stream_mode=["updates","custom"])` 双流合并——updates 流转 status/sources，custom 流（节点内 `get_stream_writer()`）转 token。

## 6. 防编造设计（硬性要求的三道防线）

1. **生成只依据给定资料**：ANSWER_SYSTEM 明确「只使用参考资料中的内容作答，不得使用你的先验知识」；资料不足以回答时主动说明
2. **降级话术不经过模型**：检索耗尽时返回固定模板「资料库中未查询到相关资料…」，从机制上排除模型临场发挥
3. **引用溯源可核对**：正文 [n] 标注与来源卡片一一对应（卡片给出文件名 + 定位 + 原文片段），答辩时任何一句回答都可当场验证出处

实测护栏（P6 E2E）：上传唯一内容资料 → 提问命中并引用该文件 → 删除资料 → 同一问题立即转为降级话术，验证「向量删除即知识删除」。

## 7. 数据模型（5 张表）

- `Course`：课程（名称唯一）
- `Document`：资料元数据 + 入库状态（parsing/indexed/failed）与 chunk_count
- `ChatSession`：会话（title 取首问截断），关联课程可空，`user_id` 归属用户
- `ChatMessage`：消息（assistant 消息附带引用来源 JSON）
- `User`：账号（username 唯一、bcrypt 密码哈希、role ∈ student/admin）

> **存量库迁移**：`create_all` 只建新表、不会给已存在的表加列，
> 所以 `init_db()` 在建表后跑一次 `PRAGMA table_info` 检查，缺列就 `ALTER TABLE ADD COLUMN`。
> 升级后老会话的 `user_id` 为 NULL，对任何用户都不可见（等价于归档），不会串号。
> 该补列逻辑只对 SQLite 生效，重复执行安全（幂等）。

## 8. 已知边界（答辩时可主动说明）

- 扫描版 PDF 检测后明确报错，OCR 为预留扩展点（rapidocr-onnxruntime）
- PPT/PDF 中的图片内容不参与检索（多模态是范围外声明）
- 单机 SQLite + Chroma 面向课程规模；多用户高并发可换 PG + 向量服务
