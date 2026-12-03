# 面向课程的 RAG-Agent 答疑助手

课程设计项目：学生上传课程资料（PDF / PPTX / DOCX），系统解析切块并建立向量索引；学生提问时，Agent 检索资料、**流式回答并标注引用来源**。检索不到时明确回答「资料库中未查询到相关资料」，**绝不编造**。

## 功能特性

- **文档解析入库**：三种格式（PDF / PPTX / DOCX）后台解析，状态流转可见（解析中 → 已索引 / 失败 + 中文原因）
- **RAG 智能问答**：手写 LangGraph 状态机——意图路由（课程问题 / 闲聊）、多轮 query 改写（指代追问）、相关性判断、检索不足重试后降级
- **引用溯源**：回答正文标注 [1][2]，来源卡片展示文件名、页码/幻灯片号/章节、相似度与原文片段
- **多轮对话**：会话持久化、刷新恢复历史、相似问题推荐一键追问
- **资料库管理**：课程管理、多文件上传、删除（向量同步清理）、重建索引
- **数据统计**：知识库规模与使用情况总览（课程 / 资料 / 切块 / 会话 / 消息）
- **登录与角色权限**：学生自助注册，管理员功能（资料库管理、新建课程、数据统计）仅管理员可见；
  会话归属到个人，学生之间互不可见

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.13 + FastAPI（SSE 流式、自动 OpenAPI 文档） |
| RAG / Agent | LangChain + **手写 LangGraph 状态机**（非黑盒 Agent，每个节点可单独讲原理） |
| 对话模型 | DeepSeek API（模型名与端点全部走 `.env` 配置） |
| 向量模型 | 硅基流动 `BAAI/bge-m3`（1024 维；DeepSeek 官方无 embedding 接口） |
| 向量库 | ChromaDB（本地持久化，按课程/文档过滤检索） |
| 文档解析 | PyMuPDF / python-pptx / python-docx（扫描版检测，OCR 留扩展点） |
| 数据库 | SQLite + SQLAlchemy（课程/资料/会话/消息/用户五张表） |
| 认证 | JWT（PyJWT）存 HttpOnly Cookie + bcrypt 密码哈希 |
| 前端 | Vite + Vue3 + TypeScript(strict) + Element Plus + Pinia |

> 关于向量模型：DeepSeek 官方 API 只提供对话模型（`/v1/embeddings` 返回 404），
> 因此向量化单独选用硅基流动的 `BAAI/bge-m3`。二者都遵循 OpenAI 兼容协议，
> 统一由 `services/llm.py` 的工厂函数构造，更换服务商只需改 `.env` 配置。

## 快速开始

### 环境要求

- Python 3.13（本机 `py` 启动器无 3.13，用 miniconda 的 python 创建 venv）
- Node.js 20+ 与 npm

### 1. 启动后端

```bash
cd backend

# 创建虚拟环境并安装依赖
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
# source .venv/bin/activate && pip install -r requirements.txt  # macOS / Linux

# 配置密钥
cp .env.example .env        # 编辑 .env，填入 DEEPSEEK_API_KEY 与 EMBEDDING_API_KEY

# 启动服务
.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000
```

首次启动会自动创建管理员账号，用户名与密码取自 `backend/.env` 的
`ADMIN_USERNAME` / `ADMIN_PASSWORD`（默认 `admin` / `admin123`）。
学生账号在登录页自行注册。

登录相关的环境变量：`JWT_SECRET_KEY`（必填，留空则无法登录）、`JWT_EXPIRE_MINUTES`（默认 7 天）。

启动后可访问：

- 健康检查：http://localhost:8000/api/health
- 接口文档：http://localhost:8000/docs

### 2. 启动前端

```bash
cd frontend
npm install
npm run dev                # http://localhost:5173
```

Vite 已配置代理把 `/api` 转发到 `http://localhost:8000`。

### 3. 准备演示数据

三种样例资料（「数据库系统原理」课程：PDF 讲义 / PPT 课件 / Word 实验指导书）：

```bash
cd backend
.venv/Scripts/python.exe -m tests.fixtures.samples   # 生成到 tests/fixtures/samples/
```

然后在网页「资料库」页新建课程「数据库系统原理」并上传这三份文件，等待状态变为「已索引」。

### 4. 冒烟验证

```bash
cd backend
.venv/Scripts/python.exe -m pytest                       # 139 个离线测试（不调用外部 API）
.venv/Scripts/python.exe -m scripts.ask --graph          # 导出状态机 Mermaid 图
.venv/Scripts/python.exe -m scripts.ask "什么是聚簇索引？"   # 命令行问答（打印节点轨迹）
```

浏览器打开 http://localhost:5173 → 「智能问答」页点示例问题即可体验流式问答。

## 配置说明

所有可变项都在 `backend/.env` 中（从 `.env.example` 复制），修改配置无需改动代码：

| 配置项 | 说明 |
|---|---|
| `DEEPSEEK_API_KEY` | DeepSeek 对话模型密钥（必填） |
| `DEEPSEEK_CHAT_MODEL` | 对话模型名，官方更名时只改这里 |
| `EMBEDDING_API_KEY` | 硅基流动密钥（必填，用于向量化） |
| `EMBEDDING_MODEL` | 向量模型名，默认 `BAAI/bge-m3` |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | 切块长度与重叠字符数（默认 500 / 80） |
| `RETRIEVE_TOP_K` | 检索返回的候选块数量（默认 6） |
| `RETRIEVE_SCORE_THRESHOLD` | 相似度阈值，低于此值视为不相关（默认 0.55） |
| `MAX_UPLOAD_MB` | 单文件上传大小上限（默认 20） |
| `JWT_SECRET_KEY` | JWT 签名密钥（必填；留空时登录接口会报服务端错误） |
| `JWT_EXPIRE_MINUTES` | 登录态有效期，分钟（默认 10080，即 7 天） |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | 预置管理员账号（仅首次启动、库中无管理员时生效） |

## 目录结构

```
course-rag-agent/
├── backend/
│   ├── app/
│   │   ├── main.py             # 应用入口：路由注册 + 全局异常处理器
│   │   ├── config.py           # pydantic-settings 读 .env（模型名/阈值全部可配）
│   │   ├── api/routes/         # auth / chat（SSE 主链路）/ courses / documents / sessions / stats
│   │   ├── api/deps.py         # get_current_user / require_admin 两个鉴权依赖
│   │   ├── core/               # {success, data, error} 统一格式 + 错误码 + security（bcrypt/JWT）
│   │   ├── db/                 # 五张表 ORM 模型 + 会话工厂（含存量库补列迁移）
│   │   ├── schemas/            # Pydantic 请求/响应 DTO
│   │   └── services/
│   │       ├── document/       # 三种解析器 + 扩展名注册表（统一 ParsedBlock 协议）
│   │       ├── rag/            # 状态机：state / nodes（7 个节点）/ graph / prompts
│   │       ├── ingest.py       # 入库流水线（后台任务：解析→切块→向量化→回写状态）
│   │       ├── splitter.py     # 中文递归切块
│   │       ├── vector_store.py # Chroma 门面（增/删/按课程过滤检索）
│   │       └── llm.py          # 对话/向量模型工厂
│   ├── scripts/ask.py          # 命令行调试：走完整状态机，打印节点轨迹
│   ├── tests/                  # pytest（解析/切块/状态机/会话/统计 API，全部离线）
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── src/
│       ├── api/                # axios 统一解包 + 各模块接口封装
│       ├── utils/sse.ts        # fetch+ReadableStream 手写 SSE 解析（防中文乱码）
│       ├── utils/markdown.ts   # markdown-it + DOMPurify，流式只渲染已完成段落
│       ├── stores/             # Pinia：user（登录态/角色）/ chat（会话/流式）/ course（资料库/轮询）
│       ├── router/index.ts     # 路由守卫：登录拦截 + 管理员页拦截
│       ├── views/              # LoginView / ChatView / LibraryView / StatsView
│       └── components/         # chat/*（会话侧栏/消息/来源卡片/输入框）、library/*
└── docs/                       # 架构说明 / 答辩讲稿 / 进度记录 / E2E 截图
```

## API 摘要（统一 `{success, data, error}`）

| 接口 | 权限 | 说明 |
|---|---|---|
| `GET /api/health` | 公开 | 健康检查（模型与密钥配置状态） |
| `POST /api/auth/register` | 公开 | 学生注册（成功后自动登录） |
| `POST /api/auth/login` | 公开 | 登录（JWT 存 HttpOnly Cookie） |
| `POST /api/auth/logout` | 登录 | 退出登录 |
| `GET /api/auth/me` | 登录 | 当前登录用户 |
| `GET/POST /api/courses` | 登录 / 管理员 | 课程列表 / 新建 |
| `POST /api/courses/{id}/documents` | 管理员 | 批量上传（立即返回，后台解析） |
| `GET /api/courses/{id}/documents` | 登录 | 资料列表（含状态/切块数） |
| `DELETE /api/documents/{id}` | 管理员 | 删除（记录 + 向量 + 文件一并清理） |
| `POST /api/documents/{id}/reindex` | 管理员 | 重建索引 |
| `GET /api/documents/{id}/chunks` | 管理员 | 查看切块内容 |
| `POST /api/chat/stream` | 登录 | **SSE 流式问答主链路**（status / sources / thinking / token / done / error） |
| `POST /api/chat` | 登录 | 非流式问答（调试用） |
| `GET /api/sessions` / `GET /api/sessions/{id}/messages` / `DELETE /api/sessions/{id}` | 登录（仅本人） | 会话管理 |
| `GET /api/stats` | 管理员 | 数据统计（总览 + 按课程分组） |

> 「登录」指任意已登录用户，「管理员」指 `role = admin`；未登录一律返回 `UNAUTHORIZED`，
> 权限不足返回 `FORBIDDEN`。会话类接口按 `user_id` 过滤，访问他人会话与访问不存在的会话同样返回
> `SESSION_NOT_FOUND`（不泄露会话是否存在）。

## 答辩材料

- [docs/architecture.md](docs/architecture.md) — 系统架构与核心技术说明（含状态机图）
- [docs/defense_script.md](docs/defense_script.md) — 答辩讲稿与演示脚本（含 10 问彩排记录）
- [docs/PROGRESS.md](docs/PROGRESS.md) — 开发过程记录（含踩坑与关键决策）

## 注意事项

- `backend/data/`（SQLite 数据库、上传文件、ChromaDB 向量库）与 `.env` 均为运行时数据，不纳入版本控制
- Windows 本机开发建议 uvicorn **不加 `--reload`**（SSE 长连接下热重载会卡死）
- 生成中文 PDF 演示资料时注意字体：PyMuPDF 需 `fontname="china-s"`，否则中文变 `?`
- 图片型资料（扫描版 PDF、PPT 中的图片）暂不支持，解析器已预留 OCR 扩展点
