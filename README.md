# btw-plugin-market

面向 CodeBuddy 插件市场适配的插件集合（Directory 类型的 CodeBuddy 插件市场），用于沉淀与分享为 CodeBuddy IDE / CLI 适配的插件、技能、命令、规则与 Hooks，后续会持续补充新插件。

## 插件清单

| 插件 | 说明 |
|------|------|
| [session-handoff](./plugins/session-handoff) | 跨会话任务交接：`/start-task` 与 `/end-task` 沉淀任务文档，临近上下文压缩前由 hooks 主动提醒收尾 |
| [hello-plugin](./plugins/hello-plugin) | 示例插件模板：包含技能、斜杠命令、规则，可作为新建插件的起点 |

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
```

> 修改插件内容后，本地市场不会自动同步，执行 `/plugin marketplace update btw-plugin-market`，
> 或卸载重装插件（`/plugin uninstall` → `/plugin install`）才会生效。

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

- `hooks/hooks.json` 注册 `Stop` 与 `PreCompact`，由 `hooks/session_watch.py`（Python3 标准库）处理。
- 准确度：读取会话 transcript 中 CodeBuddy 判断压缩所用的 `lastTokens`，对照模型上下文上限（本地模型缓存 / 配置覆盖）与压缩阈值；默认在压缩阈值的 85%（如 deepseek 阈值 0.5 → 约 42.5% 窗口）由 Agent 主动提醒。
- `PreCompact` 会记录实测压缩阈值比例做校准，并在压缩时注入 customInstructions 保留任务文档路径与关键信息。
- 仅在调用过 `/start-task` / `/end-task` 或工程存在 `Docs/*/task.md` 时生效。
- 可选配置 `~/.codebuddy/session-handoff/config.json`：`disabled`、`warn_buffer_ratio`（默认 0.85）、`default_compact_ratio`（默认 0.5）、`context_window_overrides`（按模型覆盖 `maxInputTokens`）；运行状态保存在 `~/.codebuddy/session-handoff/`。
- 生效方式：插件安装/更新后需 `/plugin marketplace update btw-plugin-market` 或卸载重装插件。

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
│   └── session-handoff/
│       ├── .codebuddy-plugin/plugin.json
│       ├── skills/{start-task,end-task}/SKILL.md
│       ├── hooks/{hooks.json,session_watch.py,session_watch_*.py}
│       └── assets/task-doc-template.md
└── README.md
```

### 新建一个插件

1. `mkdir -p plugins/<plugin-name>/.codebuddy-plugin`
2. 写 `plugins/<plugin-name>/.codebuddy-plugin/plugin.json`（`name`、`description` 必填）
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
| Skill | `skills/<name>/SKILL.md` | frontmatter：`name`(可省)、`description`(必填，写清何时触发)、`allowed-tools` |
| Command | `commands/<name>.md` | frontmatter：`description`、`allowed-tools`、`argument-hint`；子目录 `a/b.md` → `/a:b` |
| Agent | `agents/<name>.md` | frontmatter：`description`、`tools`、`model`、`color` |
| Rule | `rules/**/*.md` | frontmatter：`alwaysApply`(默认 true)、`paths`(glob)、`enabled` |
| Hooks | `hooks/hooks.json` | 事件 → matcher 正则 → `{"type":"command","command":"..."}`；脚本用 `${CODEBUDDY_PLUGIN_ROOT}` 定位 |
| MCP | `.mcp.json` | `{"mcpServers": {...}}` 或 `{"<name>": {...}}` |
| LSP | `.lsp.json` | `{"<lang>": {"command": "...", "extensionToLanguage": {".x": "lang"}}}` |

### 注意事项

- 市场 `name` 用 kebab-case，无空格；插件 `name` 同理，且需与目录一致便于维护
- 插件条目默认 `strict: true`，即必须存在 `.codebuddy-plugin/plugin.json`；设 `"strict": false` 可省掉该文件、直接用市场条目当清单
- 插件安装后会复制到 `~/.codebuddy/plugins/`，因此不要在插件里依赖市场目录的相对路径，统一用 `${CODEBUDDY_PLUGIN_ROOT}`
- 若要让团队自动安装，在 `.codebuddy/settings.json` 里配 `extraKnownMarketplaces` + `enabledPlugins`

## License

[MIT](./LICENSE)
