# 明意 · Clarify-Local

本地化个人提示词澄清与精修工作台。Docker 单容器部署，局域网浏览器访问，对接内网与云端多协议模型 API。

规则层移植自开源项目 [逐岚·明意（ZhulanPrompt）](https://github.com/mkkkzhulan/ZhulanPrompt)（macOS 原生版），
并针对本地/Docker 场景补齐多段占位符锁词、多模型路由、SQLite 持久化、内网端点智能隐私策略与整库备份导入。

> **开源协议提示**：上游 `mkkkzhulan/ZhulanPrompt` 当前未包含 `LICENSE` 文件（默认保留所有权利）。若本 fork 仓库长期保持公开状态，建议与上游作者沟通确认开源协议。

## 工作流

写原话 → 本机追问 → 本机成稿 →（可选）发送预览 → 模型精修 → 后置校验 → 产物微调 / 对比 / 导出与版本历史

## 已实现

**本机侧（零网络）**
- 场景自动识别（软件 / 研究 / 创新 / 办公 / 交接 / 生活）与 12 类追问库；权限类问题不给自动推荐
- 追问卡片支持「按推荐填选」（仅批量填入带保守推荐的题目，跳过需人工确认的权限题）
- 本机成稿：原话 + 材料 + 已确认选择 + 至多一条场景补充提示；原话已清楚时原样返回
- 逐字任务识别（翻译、只回复一句、其余不变、只改错别字）→ 不扩写
- 约束词、数值与单位、锁定原句、缺项扫描
- 本机核对提示（重试与写入、合格判定、比例口径、明确偏好）
- 草稿自动保存（停笔 1.2s 仅写 `state_json`，不刷轮次/版本；无痕与敏感内容跳过）

**发送预览与精修**
- 发送预览：显示将发送的全文，可勾选不发送补充材料 / 表达偏好 / 选择记录；预览后改动原话、选择或切换模型即失效（409）
- 模型追问右侧栏：宽屏固定在右侧，`ai.*` 追问受控回显并随预览/精修完整携带问题文本
- 精修指令采用 0.2.0 体系：先判定该交什么、收件人与代拟层区分、数字与权限纪律、场景 focus
- 输出协议：`intent / cautions / questions(带 reason) / body / why`（XML 流式，兼容 JSON）
- 思考过程单独流式展示，不混入产物；支持前端取消与 SSE 断连自动中止上游请求

**后置校验链**
1. 回复含凭据 → 丢弃
2. 权限反转（原话禁止的操作出现在产物里）→ 拦截
3. 逐字任务 → 沿用原话
4. 产物里的「N 次」在原材料找不到依据 → 退回原话
5. 锁词缺失 → 拦截（弱模型直接逐字照抄原句而省略 `<<LOCKED_XX>>` 时兜底放行并温和提示）
6. 范围限制丢失、新增未授权操作 → 提示复核
7. 数字或单位未原样出现 → 提示复核

**隐私与加密**
- 三级评估：正常 / 内部数据 / 凭据；输入时实时展示命中原因
- 内网/本地端点智能策略：指向 `localhost` / `127.0.0.1` / `host.docker.internal` / RFC1918 私网段的 Provider 自动放行**仅命中内网 IP** 的需求（也允许本机草稿/历史保存）
- 公网 Provider 或其他内部敏感词：发送预览弹窗提供「已知晓包含内部/敏感信息，仍继续发送」二次确认勾选框（默认不勾选），放行时会在产物核对要点留痕
- `CREDENTIAL`（密钥/口令/私钥/Token）及未写完联系方式/凭据字段始终硬拦截，不可绕过
- API Key 静态加密：优先使用环境变量 `SECRET_KEY`；留空时自动在 `${DATA_DIR}/.secret_key` 生成并持久化随机密钥（权限 `0600`），平滑兼容旧明文 Key
- 无痕模式：本次不写历史，也不触发草稿自动保存

**产物与历史**
- 历史详情弹窗：完整查看原文、轮次记录、思考过程与版本历史；侧栏支持「作为新需求」克隆（保留原话与设置，清空问答与材料）
- 产物正文直接微调：支持在结果区编辑正文并保存为新版本（含锁词提醒）
- 版本历史（每会话保留最近 12 版），可恢复任意一版并带回当时的设置与选择
- 多版本自由对比：Diff 支持下拉选择任意历史版本作为基准，并对超长文本做防卡顿保护
- 完整导出菜单：Markdown（`.md`）、接续任务稿（`handoff`）、拆分分阶段稿（`stages`，各段可单独复制）
- 占位符锁词：`[[原句]]` → `<<LOCKED_XX>>` → 校验 → 字节级还原

**模型管理、备份与开放接口**
- 多 Provider / 多模型管理：支持新增、**编辑**、启停、删除、连通测试、拉取模型、模型可调用性测试
- 协议支持：`openai_compatible`、`anthropic_compatible`、`gemini`（Google Generative Language API）
- 个人专属指令（版本历史 + 回滚 + 一键复制 / 导出 `AGENTS.md` 片段）
- 整库 JSON 备份与增量导入（导出自动剥离 API Key，不泄露密钥）
- 对外开放 `POST /api/v1/clarify`（支持 `local` 与 `refine`，可选同步 JSON 或 SSE 流式，供 Agent / 脚本调用）
- 深色 / 浅色主题

## 快捷键

- `Ctrl/⌘ + Enter`：本机整理（不联网）
- `Ctrl/⌘ + Shift + Enter`：打开发送预览
- `Ctrl/⌘ + Shift + C`：复制当前产物正文
- `Ctrl/⌘ + Shift + D`：切换「看改动」对比
- `Esc`：关闭预览弹窗或停止流式生成
- `Ctrl/⌘ + N`：新建需求
- `Ctrl/⌘ + ,`：打开模型与 API 设置

## 未实现（后续按需排期）

- 3 问冷启动引导、SQLite FTS5 全文检索、导出通用 `SKILL.md`
- 语音听写、macOS 系统服务与快捷窗口（参考实现特有，本项目不适用）

## 本地开发与测试

```bash
# 后端
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000

# 验收测试
.venv/Scripts/python.exe backend/tests/test_core.py         # 核心规则、隐私与锁词兜底
.venv/Scripts/python.exe backend/tests/test_llm_client.py   # 多协议客户端与内网端点判定
.venv/Scripts/python.exe backend/tests/test_api.py          # API 集成、加密、备份与鉴权测试

# 前端
cd frontend && npm install && npm run dev     # http://127.0.0.1:5173
npm run build                                # 产物在 frontend/dist，后端同源托管
```

## 部署与升级

```bash
cp .env.example .env      # 按需填写 ACCESS_PASSWORD / SECRET_KEY
docker compose up -d --build
```

访问 `http://<宿主机内网IP>:8090`。当前线上实例：`http://192.168.2.252:8090`
（代码在 252 的 `/opt/clarify-local`，数据卷 `/mnt/LXC/clarify-local/data`）。

### 方式 A：Git 仓库拉取更新（推荐用于克隆部署）

```bash
git pull origin docker
docker compose up -d --build
docker image prune -f
```

### 方式 B：压缩包覆盖更新（适用于本地无 `.git` 目录同步至远程服务器）

```bash
tar czf - --exclude=./.venv --exclude=./.tmp --exclude=./frontend/node_modules \
  --exclude=./frontend/dist --exclude=./data --exclude=__pycache__ --exclude='*.pyc' --exclude=./.env . \
  | ssh 252 "cd /opt/clarify-local && rm -rf frontend/src backend/app && tar xzf - -C /opt/clarify-local"
ssh 252 "cd /opt/clarify-local && docker compose up -d --build && docker image prune -f"
```

> 方式 B 中 `rm -rf frontend/src backend/app` 仅用于清除 tar 不会删除的残留旧源码文件；请勿在含 `.git` 的工作区使用该命令，以免误删跟踪文件。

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

全部数据在 `${DATA_DIR}/clarify.db`（Provider 密钥、会话、版本历史、专属指令）。
既可直接备份 `${DATA_DIR}` 目录（连同 `.secret_key` 一起保留），也可以在「设置 → 数据备份与导入」中导出不含 API Key 的 JSON 备份。
