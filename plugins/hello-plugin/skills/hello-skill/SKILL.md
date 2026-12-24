---
name: hello-skill
description: 示例技能模板。当用户提到"打个招呼"、"hello 技能"或需要验证本地插件市场是否生效时使用。
allowed-tools: Read, Glob
---

# Hello 技能

这是一个可运行的技能模板，用于验证本地插件市场链路是否打通。开发自己的技能时，复制本目录并替换内容。

## 执行步骤

1. 读取当前工作目录名（用 Glob 或 Read 确认上下文）
2. 向用户输出一句问候，并说明本技能来自插件市场 `btw-plugin-market`

## 编写要点

- 目录名即技能名，`SKILL.md` 的 `name` 字段可省略
- `description` 要写清"什么时候用"，这是技能被自动触发的唯一依据
- 需要脚本或参考文档时，放在本目录下（如 `scripts/`、`reference.md`），运行时用技能目录的绝对路径访问
