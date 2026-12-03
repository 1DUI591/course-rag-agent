# 开发进度记录

> 本文件记录跨会话的开发状态与关键决策，便于中断后续接。
> 最后更新：2026-10-13（P9 登录与角色权限完成）

## 项目位置与启动

- 项目根：`D:\Agent\AICoding\course-rag-agent`（AICoding 仓库的子目录，非独立仓库）
- 当前分支：`feat/course-rag-agent`
- 后端启动：`cd backend && .venv/Scripts/python.exe -m uvicorn app.main:app --port 8000`
  （Windows 下**不要加 `--reload`**：SSE 长连接时热重载会卡死）
- 前端启动：`cd frontend && npm run dev`（http://localhost:5173）

## 环境要点

- 本机 `py` 启动器只有 3.14 与 3.11；Python 3.13.12 来自 miniconda，venv 用 `python -m venv .venv` 创建
- Node v24 + npm 11；Vite 8.3 + TypeScript 6.0（官方模板生成的版本比原计划新）
- 已安装：fastapi 0.141、langchain 1.4、langgraph 1.2.11、chromadb 1.5.9、pymupdf 1.28（另有 fastembed 已装但当前方案不用）

## 关键决策（与原计划的偏差）

**DeepSeek 官方 API 不提供 embedding 接口** —— 实测 `/models` 只返回 `deepseek-flash` 和 `deepseek-v4-pro` 两个对话模型，`/v1/embeddings` 返回 404。
（此前网络搜索得到的"DeepSeek 有 deepseek-embedding 模型"是过时/错误的第三方教程内容。）

因此向量化改为**硅基流动 `BAAI/bge-m3`**（1024 维，OpenAI 兼容协议）。
两者通过 `services/llm.py` 的两个工厂函数分别构造，配置项独立，更换服务商只改 `.env`。

**必须设置 `check_embedding_ctx_length=False`（踩过的坑，务必保留）** ——
LangChain 的 `OpenAIEmbeddings` 默认在本地用 tiktoken 分词，把 **token 整数 ID 数组**
作为 `input` 发给服务端（OpenAI 官方支持这种入参）。硅基流动不支持，会把整数
当成另一段文本编码，返回一个**看起来完全正常、实则与原文无关**的向量，且不报任何错。

后果是检索排序静默失效，实测（修复前）：

| 查询 | 内容 | 分数 |
|---|---|---|
| 什么是聚簇索引？ | 「授课教师：张老师」（无关） | **0.672** |
| 什么是聚簇索引？ | 真正含"聚簇索引"的段落 | **0.308** |

修复后同一组对比：相关 0.659、无关 0.32~0.36，阈值 0.55 正好落在空隙里。
回归护栏见 `tests/test_llm.py`。

## 阶段状态

- [x] **P0 脚手架** — 后端 FastAPI 骨架 + 前端 Vite/Vue3/Element Plus + 统一响应格式 + 配置体系
      （已验证：三页路由可切换、Vite 代理生效、无控制台错误）
- [x] **P1 模型接入** — 对话模型（DeepSeek）与向量模型（硅基流动）均实测连通
      （`scripts/ask.py` 返回中文回答；embedding 返回 1024 维向量）
- [x] **P2 解析与入库** — 已完成，见下（链路上传→解析→切块→向量→检索已闭环并实测）
- [x] **P3 LangGraph 状态机** — 已完成并实测四条分支（见 P3 明细）
- [x] **P4 流式输出与聊天界面** — SSE 主链路 + 聊天 UI 已闭环，浏览器实测通过（见 P4 明细）
- [x] **P5 多轮对话与会话管理** — 会话 CRUD + 侧栏 + 历史恢复已闭环，浏览器实测通过（见 P5 明细）
- [x] **P6 资料库管理页与数据统计** — 上传/状态流转/删除/重建索引 + 统计页已闭环，浏览器实测通过（见 P6 明细）
- [x] **P7 异常处理与答辩材料** — README / 架构文档 / 答辩讲稿 + 10 问彩排 + 异常路径抽查（见 P7 明细）
- [x] **P8 体验优化** — 思考过程展示（可折叠区块）+ 内部步骤换快模型 + DeepSeek 官方风格 UI（见 P8 明细）
- [x] **P9 登录与角色权限** — 学生自注册 + 预置管理员 + JWT(HttpOnly Cookie) + 会话归属隔离，浏览器实测 21/21（见 P9 明细）

## P2 明细

已完成：
- `services/document/base.py` — `ParsedBlock` / `ParseResult` / 解析器协议 / `table_to_text`
- `services/document/pdf_parser.py` — PyMuPDF 逐页提取 + 扫描版检测（注意：用 `import pymupdf`，`fitz` 别名已弃用）
- `services/document/pptx_parser.py` — 文本框 / 表格 / 演讲者备注，图片仅计数
- `services/document/docx_parser.py` — 按标题样式分章节，遍历 XML 子元素保持段落与表格原始顺序
- `services/document/registry.py` — 扩展名分发；`.doc`/`.ppt` 旧格式给出转换提示
- `services/splitter.py` — 中文递归切块，`CHINESE_SEPARATORS`，输出带元数据的 `Chunk`
  已验证：21 字短块不切分；超长块切成 493/494/305 字符
- 单元测试（`tests/`）——**81 passed**（P5 新增 8 个会话 API 测试，P6 新增 3 个统计 API 测试）
  - `tests/fixtures/samples.py` — 生成 PDF / 扫描版 PDF / PPTX / DOCX 四种样例（内容是「数据库系统原理」课程，与答辩演示一致）
    测试时生成到临时目录；也可手动运行 `.venv/Scripts/python.exe -m tests.fixtures.samples`
    在 `tests/fixtures/samples/` 下产出文件用于手工上传演示（该目录已 gitignore）
  - `tests/test_parsers.py` — 三种格式解析、页码/幻灯片号/章节号定位、表格转文本、演讲者备注、损坏文件与扫描版报错
  - `tests/test_splitter.py` — 短块不切、长块不超限、内容不丢、不跨块边界、元数据与 chroma_id
  - `tests/test_registry.py` — 扩展名分发（含大小写）、`.doc`/`.ppt` 转换提示、不支持格式列出支持项
  - `tests/test_llm.py` — 锁死 `check_embedding_ctx_length=False`（见上文踩坑说明）
  - `tests/test_rag.py` — 状态机离线测试：输出解析 / 改写门 / 分支判定 / 引用来源 / 降级话术
- 工具配置：`pytest.ini`（pythonpath）、`ruff.toml`（line-length 100，已忽略 RUF001-003 全角标点误报，
  FastAPI 路由文件豁免 B008）
- `services/vector_store.py` — Chroma 门面：写入 / 按 document_id 删 / 按 course_id 过滤检索 / 列出切块 / 计数
  距离空间用 **cosine**，检索分数才是余弦相似度，与 `.env` 的阈值含义一致
- `services/ingest.py` — 入库流水线，后台任务执行，任何失败都落到 `Document.error_message`（不抛异常）
  失败时清理已写入的部分向量，保证「状态=已索引」与「向量存在」一致
- `schemas/{course,document}.py`、`api/routes/{courses,documents}.py`：
  `GET/POST /api/courses`、`POST/GET /api/courses/{id}/documents`、`DELETE /api/documents/{id}`、
  `POST /api/documents/{id}/reindex`、`GET /api/documents/{id}/chunks`
- `main.py` lifespan 调 `init_db()` 建表；向量库改为**延迟初始化**（没配密钥也能启动，health 正常报错）

待完成：无（P2 已闭环）

## P3 明细

已完成（`services/rag/` 4 个文件 + 测试）：

- `state.py` — `AgentState`（TypedDict）+ `SourceInfo`（含 to_dict/location_label 定位文案）
  trace 字段带追加 reducer，多次重试后仍能还原完整节点轨迹
- `prompts.py` — 5 组提示词集中管理：路由 / 改写 / 相关性判断 / 生成 / 相似问题推荐
  防编造规则写在 ANSWER_SYSTEM 里；降级话术是固定模板，不经过模型
- `nodes.py` — 7 个节点：route / chat / rewrite / retrieve / grade / generate / degrade
  每个节点的失败策略都显式写明（路由失败→按需检索；改写失败→用原问题；判断失败→回退分数过滤）
- `graph.py` — StateGraph 装配：route → chat / rewrite → retrieve → grade ⇄ rewrite → generate / degrade
  图编译一次全局复用；`graph_mermaid()` 从代码导出 Mermaid 图（答辩材料与代码同源）
- `scripts/ask.py` 改为走完整状态机：打印节点轨迹 + 引用来源，支持 `--graph` 导出图、`--course` 限定课程
- 测试 `tests/test_rag.py`（31 个，全离线）：模型输出解析、改写门、分支判定、引用来源、降级话术硬性声明

实测记录（course_id=1，样例数据）：

| 场景 | 轨迹 | 结果 |
|---|---|---|
| 什么是聚簇索引？ | route:knowledge → 检索 1 条 → grade 1/1 → generate | 带 [1] 引用作答，并主动声明"更深入内容未查到" |
| 你好，介绍你自己 | route:chat | 友好回应并引导课程问题 |
| 它有什么限制？（指代追问） | rewrite 补全为「聚簇索引有哪些限制？」 | 正确命中并作答 |
| 什么是第五范式的判定条件？ | 检索 0 条 → 改写重查 ×2 → degrade | 固定话术「资料库中未查询到相关资料」 |

**踩坑记录（重要）**：

1. **DeepSeek 不支持 `response_format` 强制 JSON**（`This response_format type is unavailable now`，
   400），`with_structured_output` 的 function_calling / json_mode 均不可用；
   改为**纯文本输出契约 + 正则解析**（判断输出「1,3」、推荐问题每行一条）。
2. **`bind_tools` 可用**（不强制 tool_choice 就行）——意图路由实测两个模型都能正常产生 tool_call。
3. **正则解析必须转 int**：`re.findall` 返回字符串集合，与整数下标比较永远不相等，
   导致相关性判断恒为 0（好资料被误杀）。已修并加回归测试。

实测记录（样例数据：「数据库系统原理」3 份资料，共 11 个切块）：

| 查询 | 命中 | 分数 |
|---|---|---|
| 什么是聚簇索引？ | PDF 第 2 页含该词的段落 | 0.659 |
| 成绩是怎么构成的？ | PPT 表格页 | 0.611 |
| 事务有哪四个特性？ | PPT / PDF / 小结 共 3 条 | 0.676 / 0.640 / 0.611 |
| 实验二要求做什么？ | Word 实验二章节 | 0.586 |
| 今天天气怎么样？/ 食堂几点开门？/ DeepSeek 怎么用？ | **无结果** → 走降级话术 | — |

## P4 明细

已完成：

- **后端 SSE**（`api/routes/chat.py` + `schemas/chat.py`）：
  - `POST /api/chat/stream` 主链路：`graph.astream(stream_mode=["updates","custom"])`
    双流合并 → status（节点状态）/ sources（检索命中，先于 token）/ token（回答增量）/
    done（message_id、session_id、按引用过滤的最终来源、相似问题推荐）/ error 五类事件
  - 节点通过 `get_stream_writer()` 写 token（generate/chat/degrade 三个出口统一）
  - 用户消息流前落库；助手消息完成后落库；**客户端中途断开也保存已生成部分**
  - 会话自动创建（title 取首问截断）；历史从 DB 装载进 State
  - `POST /api/chat` 非流式调试端点（走同一张图）
- **前端**（10 个文件）：`utils/sse.ts`（fetch+ReadableStream 手写 SSE 解析，
  TextDecoder 流模式防中文乱码）、`utils/markdown.ts`（markdown-it + highlight.js +
  DOMPurify 消毒；流式只渲染已完成段落防半成品闪烁）、`stores/chat.ts`、
  `api/chat.ts`、`ChatView.vue`（课程选择器 + 示例问题 + 状态行）+
  `chat/{MessageList,MessageItem,SourceCard,ChatInput}.vue`
- 修复 P0 遗留：tsconfig 缺 `@` 别名 paths（此前 vue-tsc 从未绿过）；http.ts 拦截器
  解包返回类型（`as never` + 注释说明）

实测（Playwright 无头浏览器，7 项断言全过）：

1. 欢迎页 4 个示例问题 ✓ 2. 点按后状态提示出现 ✓ 3. 生成完成状态行消失 ✓
4. 来源卡片 2 张 + 相似问题推荐 3 条 ✓ 5. 正文含 [1][2] 引用标注 ✓
6. 点推荐问题 → 4 条消息多轮追问 ✓ 7. 无关问题走闲聊分支诚实作答 ✓ 控制台无错误 ✓

截图留档 `docs/chat_e2e.png`。验证：`vue-tsc -b` 通过；后端 70 tests 通过。

**环境注意**：uvicorn `--reload` 在 Windows 上多次出现「检测到变更但卡死不重启」
（疑似 SSE 长连接未断时触发），本机开发建议**不加 --reload**，改文件后手动重启。

## P5 明细

已完成：

- **后端**（`api/routes/sessions.py` + `schemas/session.py`）：
  - `GET /api/sessions` — 按最近活动倒序（以最新消息 id 排序，稳定且不受同秒创建影响），
    附带消息数；`GET /api/sessions/{id}/messages` — 历史消息（时间升序，assistant 带来源）；
    `DELETE /api/sessions/{id}` — 会话 + 消息一并删除；不存在的会话返回 `SESSION_NOT_FOUND`
  - **时间字段序列化带 UTC 时区**：SQLite 存 UTC（naive），返回时补时区，否则前端
    `new Date()` 按本地时间解析会差 8 小时（有回归测试锁定）
  - 来源 JSON 损坏时按空列表处理，不阻塞历史展示
- **测试**（`tests/test_sessions.py`，8 个）：TestClient + 独立临时数据库
  - `tests/conftest.py` 在导入 app 前把 `DATABASE_URL` 指到系统临时目录，
    API 测试不碰开发库（pydantic-settings 环境变量优先于 .env）
  - 修复一次事故：conftest.py 此前已存在（注册 `samples` 夹具，P2 所写），
    误当作新文件覆盖导致 6 个既有测试报「fixture not found」；已从会话 transcript
    找回原内容合并恢复。全量 **78 passed**
- **前端**：`api/sessions.ts`、`stores/chat.ts`（sessions/openSession/removeSession/
  loadSessions，本地临时 id 从后端最大 id 续接防 key 冲突）、`SessionList.vue` 侧栏
  （悬停出删除 ✕ + 二次确认、今天只显时分）、`ChatView.vue` 改左右布局（新会话按钮移入侧栏）

实测（Playwright，14 项断言全过）：侧栏列表 → 新会话 → 示例问题流式问答 →
侧栏新增会话（标题/消息数正确）→ **刷新恢复**（2 条消息 + 来源卡片，历史不显相似问题标签）
→ 多轮指代追问「它有什么限制？」（历史从 DB 装载进 State，改写生效）→
刷新后 4 条消息完整恢复 → 删除会话（确认框 → 列表移除 → 回到欢迎页）→ 控制台零错误。
截图留档 `docs/chat_sessions_e2e.png`。

## P6 明细

已完成：

- **后端**（`api/routes/stats.py` + `schemas/stats.py`）：`GET /api/stats` 一次返回
  总览（课程/资料/已索引/失败/切块/会话/消息 7 项）+ 按课程分组明细。
  切块总数取 `Document.chunk_count` 求和——入库流水线保证 DB 与向量库一致，无需再连向量库
- **测试**（`tests/test_stats.py`，3 个）：空库全零、各口径正确、按课程分组。
  公共夹具（`_reset_db` / `client`）从 test_sessions.py 上移到 `tests/conftest.py` 共享。
  全量 **81 passed**
- **前端**（9 个文件）：`api/{courses,documents,stats}.ts`、`stores/course.ts`
  （上传后 2 秒轮询直到无解析中资料）、`library/{UploadPanel,DocumentTable}.vue`
  （拖拽上传、状态 tag + 失败原因 tooltip、删除二次确认、重建索引）、
  `LibraryView.vue`（课程选择/新建 + 上传 + 表格）、`StatsView.vue`（7 张数字卡片 +
  按课程表格 + 保留后端状态卡）、ChatView 课程选择器改走 course store（单一数据源）
- **踩坑记录（重要）**：PyMuPDF `insert_text` 默认字体不支持中文，中文会变 `?` 入库。
  生成演示 PDF 必须传 `fontname="china-s"`（`tests/fixtures/samples.py` 已是正确写法）

实测（Playwright，12 项断言全过）：资料库展示既有资料 → 上传唯一内容 PDF →
状态流转解析中→已索引 → 统计页数字 +1 → 聊天提问命中新资料（答案含测试资料
独有内容「9:30」+ 来源卡片指向该文件）→ 删除资料 → 同一问题走降级话术
（验证向量同步删除生效）→ 统计页数字回落 → 控制台零错误。
截图留档 `docs/library_e2e.png`、`docs/stats_e2e.png`。

## P7 明细

已完成：

- **README.md** 重写：功能特性、技术栈、快速开始（含演示数据准备）、API 摘要、
  答辩材料索引；补上两条环境注意事项（--reload 卡死、china-s 字体）
- **docs/architecture.md**：总体架构图、入库/问答两条链路时序、LangGraph 状态机图
  （由 `scripts/ask.py --graph` 导出，与代码同源）、SSE 协议表、防编造三道防线、
  数据模型与已知边界（答辩时可主动说明）
- **docs/defense_script.md**：开场白、10 问演示脚本（含每问的演示点与讲解要点）、
  原理讲解提纲、10 条预设 FAQ、风险预案（断网录屏备份等）
- **10 问彩排（真实 API）**：全部按设计走——
  知识问答带引用 ×4（pdf 第 2 页 / pptx 第 3 张 / 双来源 / docx 第 3 节）、
  多轮指代 16.4s、降级 42.7s（含两轮改写重试）、闲聊 ×2 诚实作答、课程过滤 ×2
- **异常路径抽查（Playwright 5/5）**：错误格式上传即时拦截（中文警告 + 移出列表）、
  OpenAPI 文档页可访问、不存在会话返回 SESSION_NOT_FOUND、控制台零错误
- **修复一个真 bug**：UploadPanel 的 `before-upload` 在 auto-upload=false 时选择阶段
  根本不触发，格式校验形同虚设；改为 `on-change` 立即校验（nextTick 移出列表，
  否则被 v-model 的 update 写回）
- 最终验证门：后端 81 passed + ruff 全绿；前端 vue-tsc 通过
- **提交后修复（2026-09-16 晚）**：ElMessageBox / ElMessage 在 script 中手动 import，
  不经过按需自动导入的样式解析，弹窗与 toast **完全无样式**（新建课程弹窗渲染在
  页面底部屏幕外，看起来像按钮失灵）。修复：main.ts 集中引入
  el-message / el-message-box / el-overlay / el-input 四个主题 CSS；
  浏览器实测弹窗居中、校验提示与取消正常

（遗留文件已清理、P0-P7 代码已提交；P8 变更待提交。）

## P8 明细（体验优化：思考展示 + 提速 + 新 UI）

用户反馈两个问题：等待时间长且看不到进展、界面粗糙。按用户拍板的方案实现：

1. **思考过程展示（DeepSeek 思考模式）**
   - 主模型（生成/闲聊）显式开启思考：`extra_body={"thinking": {"type": "enabled"}}`，
     推理经 `reasoning_content` 流式返回；内部步骤显式关闭（省时间与 token）
   - **langchain-openai 通用实现不提取 reasoning_content**（base.py 注明 "not extracted"），
     且流式路径调用模块级转换函数、绕不开实例方法——在 `llm.py` 新增 `DeepSeekChat`
     子类覆写 `_convert_chunk_to_generation_chunk` 把推理文本注入 additional_kwargs
   - 自定义流协议升级为 (kind, text) 二元组（thinking/answer）；SSE 新增 thinking 事件
     （先于正文 token）；前端可折叠思考区块（生成时自动展开、完成收起、点击可再展开），
     思考内容不落库（历史消息无思考区块）
2. **提速**：新增 `DEEPSEEK_FAST_MODEL=deepseek-flash` 配置；路由/改写/相关性判断/
   相似问题推荐换快模型（实测知识问答整轮约 8s，且等待全程有可见反馈）
3. **UI 柔化（DeepSeek 官方风格）**：主题色覆写为 DeepSeek 蓝 #4d6bfe（EP 全局生效）、
   渐变背景、用户渐变蓝气泡/助手白色圆角卡片、悬浮胶囊输入框（圆形渐变发送按钮）、
   浅蓝胶囊状态提示、示例问题胶囊按钮、侧栏毛玻璃、消息渐入动画
4. **修复历史遗留的核心 bug**：流式消息是普通对象，`content/thinking` 的增量修改
   **不触发 Vue 响应式**——打字机效果从未真正生效，所有内容在完成时一次性蹦出
   （P4/P5 的 E2E 只断言了"完成"没断言"中途增长"，所以一直没暴露）。
   改为 `reactive()` 后实测思考 28→129→238→362→411 字逐段增长、正文 6.1s 起流出
5. 验证：后端 87 passed（新增 6 个思考流测试）+ ruff 全绿；前端 vue-tsc 通过；
   Playwright 16/16（思考区块出现/流式增长/自动收起/点击展开/气泡样式/闲聊分支/零控制台错误）
   截图 `docs/thinking_ui_e2e.png`

## P9 明细（登录与角色权限）

需求：加登录、区分学生与管理员。经 brainstorming 定下的边界——学生自注册 + 预置管理员，
隔离到「功能权限 + 会话归属」（所有登录用户都能对全部课程提问，管理功能仅管理员，
会话只对本人可见）；**不做**管理员注册/角色升级、选课分配、改密码、Alembic、刷新令牌。
规格与计划：`docs/superpowers/specs/2026-10-13-auth-rbac-design.md`、
`docs/superpowers/plans/2026-10-13-auth-rbac.md`。

### 数据模型与存量库迁移

- 新增 `User` 表（username 唯一、bcrypt 哈希、role ∈ student/admin）
- `ChatSession` 加 `user_id`（可空 + 外键 + 索引），回答「这条会话是谁的」
- **坑（关键）**：`Base.metadata.create_all` 只建**不存在**的表，对已存在的表**不会加列**。
  开发库里已有 49 条会话，直接重启会因缺列报错。做法是在 `init_db()` 建表后跑一次
  `PRAGMA table_info(chat_sessions)`，缺 `user_id` 就 `ALTER TABLE ADD COLUMN`（仅 SQLite，幂等）
- 先在**数据库副本**上验证迁移：确认加列成功、`users` 表建出、49 条老会话一条不少且
  `user_id IS NULL`，再动真库。
  老会话 NULL 的语义是「对任何用户都不可见」（等价归档），不会串号
- 遗留小问题：`ALTER TABLE ADD COLUMN` **不会建索引**（`index=True` 只在 `CREATE TABLE` 时生效），
  老库的 `user_id` 无索引。这个数据量下无感，如实记一笔

### 技术取舍

- **bcrypt 直接用，不用 passlib**：passlib 自 2020 年停更，启动时会读已被 bcrypt 5.x 移除的
  `bcrypt.__about__.__version__` 而直接报错。只需要哈希和校验两个函数，自己写 4 行即可
- **JWT 放 HttpOnly Cookie**：localStorage 里的 token 任何 JS 都能读，XSS 即失守；
  HttpOnly Cookie 读不到，配 `SameSite=Lax` 还能挡跨站写请求。代价是 CSRF 面，按课程规模接受
- **权限判定全部落在依赖上**：路由声明 `Depends(get_current_user)` / `Depends(require_admin)`，
  业务代码里不出现权限判断；前端守卫只为体验，后端才是判定点
- **越权访问他人的会话返回「会话不存在」而不是「无权限」**：不泄露「这个会话存在」这一信息本身

### 踩坑记录

- **SSE 必须显式带 `credentials: 'include'`（否则问答直接失败）**：登录态在 Cookie 上，
  `fetch` 默认**不跨源带凭证**。前端 `utils/sse.ts` 走的是 fetch + ReadableStream（EventSource
  不支持 POST），漏了这个选项就会在登录成功后依然收到 `UNAUTHORIZED`——
  表现是「明明登录了却说我未登录」。已在 `sse.ts` 加注释锁死
- **SSE 的错误分支要单独识别 JSON**：未登录时后端返回的是统一 JSON 而不是事件流，
  解析器找不到 `event:`/`data:` 行，调用方什么提示都收不到（表现为「点了发送没反应」）。
  改为先看 `content-type`，是 JSON 就直接读 `error.message` 回调给 UI
- **修复一个真 bug（全局拦截器的分支穿透）**：`http.ts` 里
  `if (code === 'UNAUTHORIZED' && !skipAuthHandler) { ...; return }` 之后紧跟一句
  `ElMessage.error(message)`，导致带 `skipAuthHandler` 的请求（启动时探测 `/auth/me`）
  **跳过第一个分支后继续往下执行**，一进站就弹一条「请先登录」。
  改为 `code === 'UNAUTHORIZED'` 就整体提前 return，是否跳转在分支内部判断。
  这个是 Playwright 截图时肉眼发现的——自动化断言当时只查了「控制台零错误」，
  toast 不在断言范围内；已把「登录页不得有任何错误提示」补成断言

### 与规格/计划的偏差（已报告用户）

- 计划的任务 5 写「documents.py 五个路由全部 `require_admin`」，与规格 §2 权限矩阵冲突
  （矩阵明确「课程下的资料列表：学生 ✅」，且设计说明写了「学生要在问答页选课程、看资料名」，
  计划自己的测试也断言学生可访问）。**按规格执行**：资料列表用 `get_current_user`，
  其余四个读写路由用 `require_admin`
- 计划的任务 4/5/6 绿色检查点对不上（预期与实际互相矛盾），经用户确认按 4→5→6 顺序执行、
  检查点挪到任务 6 末，并把三处错误的「预期」行在计划文档里改正
- **计划外的小补充**：`/api/health` 原先只报 `api_key_configured` / `embedding_key_configured`，
  报不出 JWT 密钥是否配置——但缺了它登录接口直接用不了。补了 `jwt_secret_configured` 字段
  （含 1 个测试），这样答辩现场一条 curl 就能确认三个密钥齐了

### 测试与验证

- 后端：**139 passed**（P8 结束时 87，P9 新增 52），ruff check + format 全绿
  - 新增文件 45 个：`test_auth.py` 13 / `test_permissions.py` 20 / `test_security.py` 9 /
    `test_db_migration.py` 3
  - `test_sessions.py` 8 → 15：既有 8 个改用 `student_client` 且创建**属于自己**的会话，
    再新增 `TestSessionOwnership`（4 个）与 `TestEnsureSession`（3 个）覆盖越权路径
  - `test_stats.py` 3 个用例本身没变，只是把 `client` 换成 `admin_client`（统计接口现在是管理员专属）
  - 夹具新增 `admin_client` / `student_client` / `make_client` 三个登录态 TestClient
- 前端：`vue-tsc -b` 与 `npm run build` 均通过；`components.d.ts` 由构建自动重生成
- **端到端（Playwright 21/21）**：未登录访问 `/chat` 跳登录页且**无错误提示** →
  注册学生进问答页（侧栏只有「智能问答」+「学生」标签）→ 提问命中已索引 PPTX
  （**同时验证了 SSE 带上了 Cookie**：出现来源卡片而非未登录）→ 学生会话列表出现该会话
  （正向对照）→ 学生访问 `/stats` 被拦回 → 退出 → 管理员登录（侧栏三项齐全）→
  `/stats`、`/library` 可访问 → 第二个学生会话列表为空（看不到前一个学生的会话）→ 控制台零错误
  截图 `docs/auth_e2e.png`（登录页 / 学生视角 / 管理员统计页三张拼接）
- **接口层另跑 22 项 curl 检查**：健康检查免登录；未登录 `/api/courses`、`/api/stats` 返回
  `UNAUTHORIZED`；学生访问管理接口（统计/新建课程/删资料/看切块/上传）全部 `FORBIDDEN`；
  学生**可以**看课程列表与课程下资料列表；注册时 body 里塞 `role: "admin"` 被忽略（仍是学生）；
  重名注册返回 `USERNAME_TAKEN`；伪造 token 返回 `UNAUTHORIZED`；退出后 token 失效

## 配置要点

`backend/.env` 中三个密钥均已配置：
- `DEEPSEEK_API_KEY` — 对话模型
- `EMBEDDING_API_KEY` — 硅基流动（向量模型）
- `JWT_SECRET_KEY` — 登录令牌签名密钥（本机已写入随机生成值；留空则登录接口报服务端错误）

管理员账号：`ADMIN_USERNAME=admin` / `ADMIN_PASSWORD=admin123`（仅首次启动、库中无管理员时创建；
已有管理员时启动逻辑不覆盖，改密码要直接改库或删掉 users 表里的管理员行再重启）

切块参数：`CHUNK_SIZE=500`、`CHUNK_OVERLAP=80`；检索：`RETRIEVE_TOP_K=6`、`RETRIEVE_SCORE_THRESHOLD=0.55`

## 待办事项

- `claude_start/claude.md` 已按用户要求重写为多项目工作区说明（superpowers-zh 标记段原样保留）
- 前端模板遗留文件 `src/components/HelloWorld.vue`、`src/assets/hero.png` 等尚未清理（删除属红线操作，需先问用户）
- 前端无测试框架（只有 `vue-tsc` 类型检查 + Playwright 端到端）。P9 修的那个拦截器分支穿透 bug
  说明「只断言控制台零错误」会漏掉 UI 提示类回归，后续可考虑补 vitest 单元测试
- `docs/superpowers/`（本次的规格与计划文档）尚未提交
- P9 变更尚未提交任何 commit（用户规则：不自动提交）
