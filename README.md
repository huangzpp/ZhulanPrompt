# 明意 · Clarify-Local

本地化个人提示词澄清与精修工作台。Docker 单容器部署，局域网浏览器访问，对接内网 OpenAI 兼容模型 API。

规则层移植自开源项目 [逐岚·明意（ZhulanPrompt）](https://github.com/mkkkzhulan/ZhulanPrompt)（macOS 原生版），
并保留本项目原有的多段占位符锁词、多模型路由与 SQLite 持久化。

## 工作流

写原话 → 本机追问 → 本机成稿 →（可选）发送预览 → 模型精修 → 后置校验 → 产物与版本历史

## 已实现

**本机侧（零网络）**
- 场景自动识别（软件 / 研究 / 创新 / 办公 / 交接 / 生活）与 12 类追问库；权限类问题不给自动推荐
- 本机成稿：原话 + 材料 + 已确认选择 + 至多一条场景补充提示；原话已清楚时原样返回
- 逐字任务识别（翻译、只回复一句、其余不变、只改错别字）→ 不扩写
- 约束词、数值与单位、锁定原句、缺项扫描
- 本机核对提示（重试与写入、合格判定、比例口径、明确偏好）

**发送与精修**
- 发送预览：显示将发送的全文，可勾选不发送补充材料 / 表达偏好 / 选择记录；预览后改动内容即失效
- 精修指令采用 0.2.0 体系：先判定该交什么、收件人与代拟层区分、数字与权限纪律、场景 focus
- 输出协议：`intent / cautions / questions(带 reason) / body / why`（XML 流式，兼容 JSON）
- 思考过程单独流式展示，不混入产物

**后置校验链**
1. 回复含凭据 → 丢弃
2. 权限反转（原话禁止的操作出现在产物里）→ 拦截
3. 逐字任务 → 沿用原话
4. 产物里的「N 次」在原材料找不到依据 → 退回原话
5. 锁词缺失 → 拦截
6. 范围限制丢失、新增未授权操作 → 提示复核
7. 数字或单位未原样出现 → 提示复核

**隐私**
- 三级评估：正常 / 内部数据 / 凭据；输入时实时提示
- 命中「不要外发、仅限本地、无痕」或密钥、手机号、身份证、内网 IP → 不外发、不写历史
- 正在输入手机号 / 邮箱 / 凭据 → 暂停保存与外发
- 无痕模式：本次不写历史

**产物**
- 版本历史（每会话保留最近 12 版），可恢复任意一版并带回当时的设置与选择
- 导出 Markdown、接续任务稿、分阶段稿（各段可单独复制）
- 占位符锁词：`[[原句]]` → `<<LOCKED_XX>>` → 校验 → 字节级还原

**其他**
- 多 Provider / 多模型管理（连通测试、拉取模型、模型可调用性测试）
- 协议支持：`openai_compatible`、`anthropic_compatible`、`gemini`（Google Generative Language API）
- 个人专属指令（版本历史 + 回滚 + 一键复制）
- 深色 / 浅色主题

## 未实现

- 3 问冷启动引导、整库 JSON 备份导入、FTS5 全文检索
- 导出 `SKILL.md`、对外开放 `/api/v1/clarify`
- 语音听写、macOS 服务与快捷窗口（参考实现特有，本项目不适用）

## 本地开发

```bash
# 后端
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# 规则层验收测试（移植自参考实现的 Checks.swift，134 项）
.venv/Scripts/python.exe backend/tests/test_core.py

# 前端
cd frontend && npm install && npm run dev     # http://127.0.0.1:5173
npm run build                                # 产物在 frontend/dist，后端同源托管
```

## 部署

```bash
cp .env.example .env      # 按需填写 ACCESS_PASSWORD / SECRET_KEY
docker compose up -d --build
```

访问 `http://<宿主机内网IP>:8090`。当前实例：`http://192.168.2.252:8090`
（代码在 252 的 `/opt/clarify-local`，数据卷 `/mnt/LXC/clarify-local/data`）。

更新方式：

```bash
tar czf - --exclude=./.venv --exclude=./.tmp --exclude=./frontend/node_modules \
  --exclude=./frontend/dist --exclude=./data --exclude=__pycache__ --exclude='*.pyc' . \
  | ssh 252 "cd /opt/clarify-local && rm -rf frontend/src backend/app && tar xzf - -C /opt/clarify-local"
ssh 252 "cd /opt/clarify-local && docker compose up -d --build"
```

> `rm -rf frontend/src backend/app` 是必要的：tar 不会删除目标端已不存在的文件，残留的旧组件会让构建失败。

### 连通内网模型服务

- 网关在宿主机：Base URL 填 `http://host.docker.internal:<端口>/v1`
- 网关在局域网另一台机器：直接填 `http://<内网IP>:<端口>/v1`
- Base URL 不带 `/v1` 会自动补全
- 先「测试连通」→「拉取模型」→ 在输入框右下角选模型

### 接入 Gemini

1. 设置 → 添加 → 协议选 `gemini`（Base URL 会自动填 `https://generativelanguage.googleapis.com`，不带 `/v1beta` 会自动补全）
2. API Key 必填（Google AI Studio 获取），填好后「测试连通」应返回 200 与模型数量
3. 「拉取模型」会导入支持 `generateContent` 的模型（如 `gemini-2.5-pro`），也可以手动填模型 ID
4. 没有 Key 时不会误发：连通测试与精修都会返回 403，并提示「需要有效的 API Key」

参数映射：`temperature` → `generationConfig.temperature`，`max_tokens` → `maxOutputTokens`，
`top_p` / `top_k` / `stop` → `topP` / `topK` / `stopSequences`，`thinking_budget` → `thinkingConfig.thinkingBudget`；
其余未知参数会被忽略（Gemini 对多余字段直接返回 400）。思考内容（`parts[].thought`）会单独流式展示，不混入产物。

### 数据与备份

全部数据在 `${DATA_DIR}/clarify.db`（Provider 密钥、会话、版本历史、专属指令）。备份直接复制该目录。

## 目录

```
backend/app/
  main.py                FastAPI 入口、静态托管、访问口令
  db.py                  SQLite（WAL）、表结构与轻量迁移
  schemas.py             请求/响应模型
  routers/
    clarify.py           追问/成稿、预览、精修(SSE)、版本、导出、会话
    providers.py         Provider 与模型
    profile.py           专属指令
  services/
    ctx.py               Request（所有规则模块的输入）
    textkit.py           正则缓存与中文空白处理
    rules.py             场景分类、范围限制、追问库、推荐守卫
    taskfocus.py         任务形态识别
    composer.py          本机成稿与场景补充提示
    reviewguide.py       本机核对提示、沿用原话
    delivery.py          代拟层保护、场景检查点
    integrity.py         权限反转、逐字任务、线索冲突
    privacy.py           隐私分级与未写完私密字段
    measures.py          数字与单位保真
    evidence.py          材料策略、次数保真、退回原话
    modelwriter.py       精修指令、payload、解码与校验链
    submission.py        发送预览与字段省略
    export.py            分阶段拆分、接续任务稿
    local_parser.py      约束词/数值/锁词/缺项扫描
    lock_shield.py       占位符锁词与还原校验
    prompt_builder.py    XML 输出解析
    llm_client.py        OpenAI / Anthropic 兼容异步流式客户端
    crypto.py            API Key 静态加密（可选）
backend/tests/test_core.py   规则层验收测试
frontend/src/
  components/            工作台、追问卡、产物面板、预览弹窗、设置、专属指令
  api/client.ts          REST + SSE 客户端
  stores/                全局状态与提示条
```
