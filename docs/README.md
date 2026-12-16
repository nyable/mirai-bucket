# 文档导航

本目录整理自定义 Scoop bucket 的维护知识：既包括 Scoop 官方规则，也包括本仓库的约定、脚本和验收流程。资料最后核对日期：**2026-12-16**。

## 信息源优先级

Scoop 的 Wiki 是很好的概念说明，但部分页面更新滞后。遇到冲突时按以下顺序采用：

1. **当前 Scoop 源码与 `schema.json`**：实际安装、提取、校验行为以 `ScoopInstaller/Scoop` 的 `schema.json`、`lib/manifest.ps1`、`lib/install.ps1`、`lib/autoupdate.ps1` 和官方测试为准。
2. **官方 Wiki 与官方模板 / Contributing Guide**：字段语义和推荐写法。
3. **本仓库 `docs/` 与 Skill 约定**：只补充本 bucket 的维护约定，不放宽官方硬性要求。

已知的官方 Wiki 与当前实现差异记录在 [references.md](references.md)。

## 文档列表

| 文档 | 内容 |
| --- | --- |
| [bucket-basics.md](bucket-basics.md) | bucket 与 manifest 概念、本仓库目录结构、安装/开发/验证流程、废弃流程、当前 CI 现状 |
| [manifest-guide.md](manifest-guide.md) | manifest 字段参考、架构回退、提取/软链接/持久化/脚本行为、常见包型配方 |
| [autoupdate.md](autoupdate.md) | `checkver`、`autoupdate`、hash 提取模式、变量、测试与回滚要点 |
| [conventions.md](conventions.md) | 命名、字段顺序、格式、安全约束、自动更新策略、提交与验收门槛 |
| [testing-and-troubleshooting.md](testing-and-troubleshooting.md) | 校验脚本用法与规则编号、官方 PowerShell 工具、Windows 端到端清单、常见故障 |
| [references.md](references.md) | 官方 Wiki、源码、模板、CI 链接，以及 Wiki 与当前实现的差异 |

## 快速路径：新增一个包

1. 阅读 [conventions.md](conventions.md) 和 [manifest-guide.md](manifest-guide.md)。
2. 用 `probe github` / `probe url` 调研上游：确认许可证、正式版本、各架构资产、校验和、压缩包目录结构和入口程序。
3. 按 [manifest-guide.md](manifest-guide.md) 的字段顺序创建 `bucket/<app>.json`，模板在 `.agents/skills/scoop-bucket/assets/manifest-template.json`。
4. 配置 `checkver` 与 `autoupdate`，参考 [autoupdate.md](autoupdate.md)。
5. 运行离线校验（新包建议加 `--strict`）：

   ```powershell
   python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate --strict bucket/<app>.json
   ```

6. 在 Windows 上执行 `scoop install`、功能、持久化、升级和卸载测试，按 [testing-and-troubleshooting.md](testing-and-troubleshooting.md) 的清单逐项确认。
7. 提交前运行 `git diff --check`，并确认新增文本文件满足 UTF-8 无 BOM、CRLF、末尾换行、无行尾空格。

## 给 Agent 的操作入口

项目级 skill 位于 [`.agents/skills/scoop-bucket/SKILL.md`](../.agents/skills/scoop-bucket/SKILL.md)，内部按需加载：

- `references/package-workflows.md`：新增、更新、废弃、审计的详细流程与判断点；
- `references/manifest-patterns.md`：字段速查、常见配方和反模式；
- `references/verification.md`：校验命令、Windows 实测清单和故障处理；
- `scripts/scoop_manifest.py`：离线校验与上游探查脚本。

Skill 是基于本目录文档压缩出的可执行工作流；深入理解字段行为时仍应查阅对应文档。
