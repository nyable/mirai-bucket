---
name: scoop-bucket
description: 在 mirai-bucket 自定义 Scoop bucket 中新增、更新、修复、废弃或审计 Windows 软件包与 manifest。Use whenever the user asks to add, update, fix, deprecate, or audit a Scoop package, create or edit bucket/*.json, configure checkver/autoupdate, compute or verify hashes, or validate manifests before committing.
---

# Scoop Bucket Skill

本 skill 用于维护当前仓库（自定义 Scoop bucket）中的软件包。核心原则：**先核实上游事实，再写 manifest；只写验证过的字段，不执行不可信的下载文件，并如实报告验证范围。**

## 仓库上下文

- 工作目录应为 bucket 仓库根目录（包含 `bucket/`、`deprecated/`、`docs/`、`.agents/`）。
- `bucket/<app>.json` 是活跃 manifest；`deprecated/` 是下架历史；`scripts/<app>/` 是应用专属辅助文件，**不要**把工具脚本放进 `scripts/`。
- 深入字段说明在 `docs/manifest-guide.md`，自动更新在 `docs/autoupdate.md`，规范和验收在 `docs/conventions.md`、`docs/testing-and-troubleshooting.md`。
- 本 skill 的脚本位于 `.agents/skills/scoop-bucket/scripts/scoop_manifest.py`，模板与固定版 schema 位于 `.agents/skills/scoop-bucket/assets/`。
- 仓库所有非 YAML 文本文件要求 UTF-8 无 BOM、CRLF、末尾换行、无行尾空格、4 空格缩进（Python/PowerShell 保持各自 4 空格风格）。从模板或工具写出的文件最后都要确认格式。

## 必读规则

1. **不猜测事实**：版本号、下载 URL、SHA256、许可证、入口程序路径必须以官方 release 页面/API、仓库许可证文件或实际下载检查为准。拿不到就明确停下来询问或报告阻塞，不要编造。
2. **不执行下载文件**：调研资产时只用 `probe url` 或 7-Zip 列表查看压缩包/安装器内容；不要在编写 manifest 时运行下载的 `.exe`/`.msi`/脚本。必须做安装器实测时在 Windows 隔离测试环境进行。
3. **最小改动**：只修改当前任务相关的 manifest、必要辅助文件或文档；不要顺手重排/修复其他包。
4. **最小权限与便携优先**：能用便携 zip/exe 解压解决的不运行安装器；不默认要求管理员或 `--global`，不修改系统目录/服务/安全设置。
5. **自动更新优先**：新包默认同时提供 `checkver` 与 `autoupdate`；上游确实无可用的版本来源时，把原因写进 `##` 注释并说明这是例外。
6. **如实报告验证程度**：静态校验通过不等于安装成功；如果当前不是 Windows 或没有运行 `scoop install`，必须明确说明“尚未进行 Windows 端到端验证”。

## 按需加载参考

开始任务时先读 `references/package-workflows.md`；写 manifest 字段/选择打包方案时读 `references/manifest-patterns.md`；运行校验或准备汇报时读 `references/verification.md`。不要在每次调用时无差别加载全部文档；需要官方细节时再查 `docs/` 对应章节。

## 脚本速查

在仓库根目录用 Python 3（Windows 无 `python` 时可试 `py -3`）：

```powershell
# 静态校验（默认 bucket/；新包加 --strict 使 warning 也失败）
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate --strict bucket/<app>.json

# 查询 GitHub 正式 release / 许可证 / 资产列表 / API digest
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe github owner/repo

# 下载到临时目录、计算 SHA256、安全检查归档结构
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe url "https://.../asset.zip"

# 修改脚本自身后运行单元测试
python -m unittest discover -s .agents/skills/scoop-bucket/scripts/tests -p "test_*.py"
```

## 工作流：新增软件包

### 1. 确认范围和命名

- 确定 app 名（`bucket/<app>.json` 的文件名就是安装名）；先检查 `bucket/` 是否已存在同名 manifest，存在时转“更新/修复”而不是覆盖。检查 `deprecated/` 是否有历史同名包并了解废弃原因。
- 如果用户没给出上游仓库，先通过软件官网/仓库确认官方来源；不要用第三方转载站。

### 2. 调研上游（必须有证据）

- 用 `probe github owner/repo` 获取最新正式 release（默认忽略 prerelease）、资产名/大小/URL、API `sha256` digest、仓库许可证（`null` 或 `NOASSERTION` 时去仓库 LICENSE 文件确认）。需要特定版本时加 `--tag`。
- 用 `probe url <asset URL>` 确认可下载性、实际 SHA256、保存文件名、归档顶层目录（是否单根目录）以及候选 `.exe`/`.cmd`/`.ps1` 入口。URL 有 `#/dl.7z` 片段时按片段显示保存名。
- 确定以下事实后再写文件：
  - 版本号与 tag 的对应关系（如 tag `v1.2.3` → manifest `version` `1.2.3`，autoupdate URL 中是否带 `v`）；
  - 支持的架构及每架构资产（只有 32 位才可省略 `architecture`，否则按架构写）；
  - 校验和来源（上游 `SHA256SUMS`/`.sha256`、API digest、release notes 或只能本地下载兜底）；
  - 许可证与 homepage（官方仓库/官网）；
  - 解压后的路径、入口命令、GUI 快捷方式、是否需要 PATH 环境变量、配置/数据持久化位置；
  - 是否真的是便携包；若是安装器/MSI，确认静默参数、是否提权、如何卸载。

### 3. 选择打包方案

按优先级：便携归档（`extract_dir` + `bin`/`shortcuts`）→ 单文件便携 exe → 可被 7-Zip 解包的安装器（`#/dl.7z`）→ MSI 提取（不写废弃的 `msi` 字段）→ `installer`/`uninstaller` 脚本。决策细节与字段语义见 `references/manifest-patterns.md` 和 `docs/manifest-guide.md`。

### 4. 编写 manifest

- 复制/参考 `.agents/skills/scoop-bucket/assets/manifest-template.json`，写入 `bucket/<app>.json`，字段顺序、4 空格 JSON、CRLF、数组单元素转字符串规则按 `references/manifest-patterns.md`。
- 顶层必须有 `version`、非空 `description`、`homepage`、`license`（SPDX 或带 URL 的对象）；每个下载 URL 有对应 hash；`architecture` 内 URL/hash 成对；`checkver` + `autoupdate` 配套。
- 版本化目录/文件名变化写入 `autoupdate`；上游无校验文件时优先使用 GitHub Release digest 或 `hash.url`，最后才接受本地下载兜底。
- 注释用 `##`，不用 `_comment`；不用 `msi`；不写未文档化的 `cookie` 或 schema 未定义字段。
- 需要辅助脚本时放 `scripts/<app>/`；`pre_install` 如需持久化文件，先在该阶段创建文件。

### 5. 校验与实测

1. 运行 `validate --strict bucket/<app>.json`，修复所有 error 和 warning（新包必须零 warning）。
2. 核对 URL/hash（`probe url`；Windows 上可运行 `.\bin\checkurls.ps1 <app>`、`.\bin\checkhashes.ps1 <app>`、`.\bin\checkver.ps1 <app>`）。
3. 如果在 Windows 上：按 `references/verification.md` 做真实安装/运行/持久化/升级/卸载清单；让用户知道哪些命令运行了、结果如何。
4. 如果不在 Windows 上：只完成静态校验与上游探查，并在最终回复中明确列出“尚未执行：Windows 安装/升级/卸载/autoupdate 实测”。

### 6. 汇报

最终回复简洁列出：修改/新增的文件、采用的版本与上游来源、校验命令和结果、Windows 上未运行的测试、任何例外或风险（例如缺少上游校验和、许可证待确认、使用本地下载兜底 hash）。

## 工作流：更新、修复、废弃、审计

- **更新**：先读现有 manifest；优先在 Windows 上运行 `.\bin\checkver.ps1 <app> -Update`（必要时 `-ForceUpdate`），检查 diff 中的 URL/hash/extract_dir/bin/shortcuts，再校验与 Windows 安装测试。缺少自动更新时先评估并补 `checkver`/`autoupdate`，不要只手工改版本号。详细步骤见 `references/package-workflows.md`。
- **修复**：针对用户报告的问题（404、hash 不符、解压路径、快捷方式、持久化、安装器参数等）先复现/核实证据，再做最小修改；不要用 `checkhashes -Update` 掩盖上游资产来源变化。
- **废弃**：用 `git mv bucket/<app>.json deprecated/<app>.json`，检查其他 manifest 的 `depends`/`suggest` 引用，记录原因；不要直接删除历史。
- **审计**：运行 `validate` 查看全仓库 error/warning 和基线；只报告或按用户指定的范围修复，不要自动批量改无关 manifest。审计结论需区分静态问题与仍需 Windows 实测的风险。

## 失败处理

- 上游页面/API 抓不到、许可证无法确认、需要登录/token、资产下载失败：说明已尝试的检查和缺口，提出可选项，不要生成带猜测值的 manifest。
- `probe url` 无法检查 7z/rar/msi 且本机没有 7z：只能报告 SHA256，要求用户在 Windows 用 7-Zip 查看结构或在具备 7z 的环境重跑；不要假装知道 `extract_dir`。
- 任何脚本/测试失败时，保留失败命令与输出摘要，不要只修改测试来通过。
