# btw-plugin-market

面向 CodeBuddy 插件市场适配的插件集合（Directory 类型的 CodeBuddy 插件市场），用于沉淀与分享为 CodeBuddy IDE / CLI 适配的插件、技能、命令、规则与 Hooks，后续会持续补充新插件。

## 插件清单

| 插件 | 说明 |
|------|------|
| [session-handoff](./plugins/session-handoff) | 跨会话任务交接：`/start-task` 与 `/end-task` 沉淀任务文档，临近上下文压缩前由 hooks 主动提醒收尾 |
| [hello-plugin](./plugins/hello-plugin) | 示例插件模板：包含技能、斜杠命令、规则，可作为新建插件的起点 |
| [acceptance-criteria](./plugins/acceptance-criteria) | 验收标准制定：把“许愿式”需求转成按任务类型定制、可判定的验收指标与自检清单 |

## 快速开始

### 从 GitHub 安装

```bash
# 添加本仓库为插件市场（GitHub 仓库简写）
/plugin marketplace add BornThisWay/btw-plugin-market

# 也可以使用 Git URL
/plugin marketplace add https://github.com/BornThisWay/btw-plugin-market.git

# 查看是否添加成功
/plugin marketplace list

# 安装插件
/plugin install session-handoff@btw-plugin-market
/plugin install hello-plugin@btw-plugin-market
/plugin install acceptance-criteria@btw-plugin-market
```

```bash
# 也可用 CLI 命令（适合脚本 / CI，团队共享可加 --scope project）
codebuddy plugin marketplace add BornThisWay/btw-plugin-market
codebuddy plugin install session-handoff@btw-plugin-market --scope project
```

> 修改插件内容后，本地市场不会自动同步，执行 `/plugin marketplace update btw-plugin-market`，
> 或卸载重装插件（`/plugin uninstall` → `/plugin install`）才会生效；发布变更时须在
> `.codebuddy-plugin/marketplace.json` 中 bump 对应插件的 `version`，版本化缓存以声明版本判断是否需要更新。

### 本地目录调试

```bash
# 直接指向克隆到本地的仓库目录（也可指向 marketplace.json）
/plugin marketplace add /path/to/btw-plugin-market
/plugin marketplace list
/plugin install hello-plugin@btw-plugin-market
```

安装 `hello-plugin` 后可用 `/hello` 命令、`hello-skill` 技能验证链路。

## 插件说明

### session-handoff（跨会话任务交接）

用于解决长会话上下文压缩导致信息失真的问题：把任务进展沉淀到工程 `Docs/<日期>-<任务名>/task.md`，新会话只读 `task.md` 即可接续。

#### 技能（禁止隐式触发，仅显式调用）

| 技能 | 作用 |
|------|------|
| `/start-task [任务名\|文档路径\|任务目录]` | 无参数新建任务目录与 `task.md`；传目录固定读 `<目录>/task.md`；传 `task.md` 或任务名恢复上下文并输出简报，输出「当前任务文档：...」 |
| `/end-task [文档路径\|任务目录\|任务名]` | 默认总结本会话 `/start-task` 的那份 `task.md`（合并更新固定模块、追加会话日志、更新 frontmatter、登记 `outputs/` 产出）；完成后提示新窗口或「新建对话」后用 `/start-task` 继续 |

#### 任务目录结构

```
Docs/2026-12-24-<任务名>/
├── task.md      # 自包含交接文档：目标与背景 / 当前状态 / 已完成 / 关键决策 / 涉及文件 / 相关产出 / 未解决问题·下一步 / 会话日志
└── outputs/     # 按需存放任务过程产出（截图、日志、分析稿、脚本等），文档中以相对路径引用
```

#### 推荐流程

1. 新任务：`/start-task <任务名>`，过程产出放到同目录 `outputs/`。
2. 会话临近自动压缩时，hooks 会让 Agent 在对话里提醒；执行 `/end-task` 总结回写。
3. 新开窗口，或在当前窗口点击聊天面板「新建对话」（CodeBuddy IDE；CLI 可用 `/clear` 或 `/new`），再执行 `/start-task Docs/.../task.md` 继续。

#### 上下文提醒 hooks

- `hooks/hooks.json` 注册 `Stop` 与 `PreCompact`，由 `hooks/session_watch.py`（Python3 标准库）处理；`Stop` 提醒按 CodeBuddy Hooks 规范以退出码 2 注入反馈。
- 准确度：读取会话 transcript 中 CodeBuddy 判断压缩所用的 `lastTokens`，对照模型上下文上限（本地模型缓存 / 配置覆盖）与压缩阈值；默认在压缩阈值的 85%（如 deepseek 阈值 0.5 → 约 42.5% 窗口）由 Agent 主动提醒。模型上限默认从 `~/.codebuddy/local_storage/entry_*.info` 的 IDE 内部缓存探测（仅提取模型 ID 与 `maxInputTokens`，不上传数据），探测不到时回退到缓存中的 `default` 条目或 `default_context_window` 配置；该探测依赖 IDE 内部格式，版本升级后可能失效，必要时用 `context_window_overrides` 显式指定。
- `PreCompact` 会记录实测压缩阈值比例做校准，并在压缩时注入 customInstructions 保留任务文档路径与关键信息。
- 仅在调用过 `/start-task` / `/end-task` 或工程存在 `Docs/*/task.md` 时生效。
- 可选配置 `~/.codebuddy/session-handoff/config.json`：`disabled`、`warn_buffer_ratio`（默认 0.85）、`default_compact_ratio`（默认 0.5）、`context_window_overrides`（按模型覆盖 `maxInputTokens`）、`default_context_window`（未识别模型时的兜底窗口）；运行状态保存在 `~/.codebuddy/session-handoff/`。设置环境变量 `CODEBUDDY_SESSION_HANDOFF_DEBUG=1` 可将异常写入同目录 `debug.log`。
- 生效方式：插件安装/更新后需 `/plugin marketplace update btw-plugin-market` 或卸载重装插件。Windows 下 hooks 在 Git Bash 中执行，需保证 `python3` 可用。

### acceptance-criteria（许愿式任务验收指标）

面向“用户只提要求、AI 交付最终结果”的许愿式协作：只聚焦最终结果的验收指标，不规定执行过程，帮助用户确定验收指标是否精确、专业、全面。

- 技能 `/acceptance-criteria`（可自动触发）：判断任务类型与最终交付结果，按 `reference.md` 选取该任务类型的专业指标，生成验收指标表（维度、指标、精确可判定的达标标准、P0/P1/P2 优先级、判定方式）；
- 支持接收用户已有指标：逐条诊断模糊、不可测、缺项、冲突问题，输出「原指标 → 问题 → 修订后指标」的修订结果；
- 覆盖文档/报告、代码/软件、数据分析、设计/PPT、文案/翻译、调研/策略、图像/视频、表格交付等任务类型，并提供模糊词（“专业”“完整”“美观”等）改写为可判定标准的指南；
- 只输出结果相关的验收指标、判定规则与必要假设。

### hello-plugin（示例插件模板）

新建插件时可复制本目录作为起点，包含：

- `commands/hello.md`：斜杠命令 `/hello`，演示参数、上下文注入（`!` 命令）与 `allowed-tools`；
- `skills/hello-skill/SKILL.md`：技能模板，演示 frontmatter 与触发描述写法；
- `rules/example-rule.md`：规则模板，演示 `alwaysApply: false` + `paths` 按文件类型注入。

## 开发指南

### 目录结构

```
btw-plugin-market/
├── .codebuddy-plugin/
│   └── marketplace.json          # 市场清单（入口，必须存在）
├── plugins/
│   ├── hello-plugin/             # 一个插件 = 一个目录
│   │   ├── .codebuddy-plugin/
│   │   │   └── plugin.json       # 插件清单（strict=true 时必需）
│   │   ├── skills/
│   │   │   └── hello-skill/
│   │   │       └── SKILL.md      # 技能入口，目录名即技能名
│   │   ├── commands/
│   │   │   └── hello.md          # 斜杠命令 /hello
│   │   └── rules/
│   │       └── example-rule.md   # 规则
│   ├── session-handoff/
│   │   ├── .codebuddy-plugin/plugin.json
│   │   ├── skills/{start-task,end-task}/SKILL.md
│   │   ├── hooks/{hooks.json,session_watch.py,session_watch_*.py}
│   │   └── assets/task-doc-template.md
│   └── acceptance-criteria/
│       ├── .codebuddy-plugin/plugin.json
│       └── skills/acceptance-criteria/
│           ├── SKILL.md
│           ├── reference.md
│           └── templates/acceptance-template.md
├── tests/test_session_watch.py        # hooks 与清单一致性测试
├── .github/workflows/validate.yml     # JSON、py_compile、单测 CI
└── README.md
```

### 新建一个插件

1. `mkdir -p plugins/<plugin-name>/.codebuddy-plugin`
2. 写 `plugins/<plugin-name>/.codebuddy-plugin/plugin.json`（`name` 必填；`version` 只在市场条目中声明，避免两处版本漂移）
3. 按需创建 `skills/`、`commands/`、`agents/`、`rules/`、`hooks/hooks.json`、`.mcp.json`、`.lsp.json`
4. 在 `.codebuddy-plugin/marketplace.json` 的 `plugins` 数组里追加一条：

```json
{
  "name": "<plugin-name>",
  "source": "./plugins/<plugin-name>",
  "description": "一句话描述",
  "version": "0.1.0"
}
```

`source` 用相对市场根目录的路径；也可指向 `{"source": "github", "repo": "owner/repo"}` 或 `{"source": "url", "url": "https://...git"}`。

### 组件格式速查

| 组件 | 位置 | 格式要点 |
|------|------|----------|
| Skill | `skills/<name>/SKILL.md` | frontmatter：`name`(可省)、`description`(可选但建议写清何时触发)、`allowed-tools`、`disable-model-invocation: true`(禁止模型自动触发，仅 `/name` 手动调用)、`user-invocable` |
| Command | `commands/<name>.md` | frontmatter：`description`、`allowed-tools`、`argument-hint`；子目录 `a/b.md` → `/a:b` |
| Agent | `agents/<name>.md` | frontmatter：`description`、`tools`、`model`、`color` |
| Rule | `rules/**/*.md` | frontmatter：`alwaysApply`(默认 true)、`paths`(glob)、`enabled` |
| Hooks | `hooks/hooks.json` | 事件 → matcher 正则 → `{"type":"command","command":"..."}`；脚本用 `${CODEBUDDY_PLUGIN_ROOT}` 定位 |
| MCP | `.mcp.json` | `{"mcpServers": {...}}` 或 `{"<name>": {...}}` |
| LSP | `.lsp.json` | `{"<lang>": {"command": "...", "extensionToLanguage": {".x": "lang"}}}` |

### 注意事项

- 市场 `name` 用 kebab-case，无空格；插件 `name` 同理，且需与目录一致便于维护
- 插件版本只在 `.codebuddy-plugin/marketplace.json` 的条目中声明，改代码发布时同步 bump 版本；`plugin.json` 与条目同时设 `version` 时以 `plugin.json` 为准，容易漏改
- `rules/` 目录由插件根自动递归发现，不需要在 `plugin.json` 中声明 `rules` 字段
- 插件条目默认 `strict: true`，即必须存在 `.codebuddy-plugin/plugin.json`；设 `"strict": false` 可省掉该文件、直接用市场条目当清单
- 插件安装后会复制到 `~/.codebuddy/plugins/`，因此不要在插件里依赖市场目录的相对路径，统一用 `${CODEBUDDY_PLUGIN_ROOT}`
- 若要让团队自动安装，在 `.codebuddy/settings.json` 里配 `extraKnownMarketplaces` + `enabledPlugins`

## License

[MIT](./LICENSE)
