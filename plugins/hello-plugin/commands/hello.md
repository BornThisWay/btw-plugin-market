---
description: 示例斜杠命令，输出一句问候与当前目录信息
argument-hint: "[你的名字]"
allowed-tools: Bash, Read
---

## Context

- 当前工作目录: !`pwd`
- 当前分支: !`git branch --show-current 2>/dev/null || echo "not a git repo"`

## 你的任务

向用户输出一句问候。

- 若用户提供了名字（`$ARGUMENTS`），称呼该名字
- 否则称呼"朋友"
- 附上上面 Context 中的当前工作目录
