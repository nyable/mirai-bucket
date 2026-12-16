# 本仓库规范与安全约束

本文把 Scoop 官方投稿规范（Contributing Guide / Wiki）与本仓库的实际约定合并成可执行的检查清单。若与官方 schema 冲突，以 schema 为准。

## 1. 文件、命名与目录

- 新 manifest 放 `bucket/<app>.json`，一个 app 一个文件；`<app>` 即安装名，提交后不要随意改名。
- 新包建议使用小写、连字符风格（例如 `my-tool.json`），避免与已有包冲突；已有包（如 `ContextMenuManager.json`、`Snap2HTML.json`）不要仅为了大小写重命名，以免破坏用户安装名。
- 应用专属的辅助脚本、`.reg` 文件放 `scripts/<app>/`，不要放在仓库根目录或 `scripts/` 顶层。
- 下架包移到 `deprecated/<app>.json`，不要直接删除历史（除非有明确原因）。
- 不把下载的二进制、压缩包、缓存、密钥提交进仓库。
- 不改与当前包无关的 manifest、CI 或脚本；一次提交聚焦一个包（及它必需的辅助文件）。

## 2. 字段顺序

按官方 Contributing Guide 推荐顺序排列（不存在的字段跳过）：

```text
##
$schema
version
description
homepage
license
notes
depends
suggest
architecture (url, hash)
url
hash
extract_dir
extract_to
pre_install
installer
innosetup
post_install
env_add_path
env_set
bin
shortcuts
psmodule
persist
pre_uninstall
uninstaller
post_uninstall
checkver
autoupdate
```

说明：

- 只有 32 位下载时可以不用 `architecture`，顶层直接写 `url`/`hash`；否则按官方规范使用 `architecture`。
- `##` 不需要时删掉；不要用 `_comment`。
- 校验器 `STYLE001` 会提醒顶层字段顺序不符（warning，`--strict` 下失败）。

## 3. 格式规范

本仓库 `.editorconfig` / `.gitattributes` 和官方文件测试要求：

- UTF-8 **无 BOM**；
- 所有非 YAML 文本文件（含 manifest、Markdown、Python 脚本、PowerShell 脚本）统一 **CRLF** 换行；YAML 可以使用 LF；
- 文件末尾有换行；
- 无行尾空格；
- 缩进使用空格，不使用 tab；JSON 固定 4 空格、Python 保持 4 空格；
- manifest 使用标准 4 空格美化 JSON（数组多行展开）。在 Windows 上可用 `.\bin\formatjson.ps1 <app>` 修正，或按同样格式手写。
- 如果数组只有一个元素且 schema 允许字符串，直接写成字符串（`STYLE002`）：
  - 正确：`"bin": "tool.exe"`、`"extract_dir": "tool"`、`"url": "https://..."`；
  - 例外：单个 `bin` 别名 shim 必须保留外层数组，例如 `"bin": [["tool.exe", "alias"]]`；`shortcuts` 始终是数组的数组；`persist` 的单个重命名映射 `[["old", "new"]]` 也保留结构。
- 文档也要遵守 CRLF 等规则，因为官方 `Scoop-00File.Tests.ps1` 会扫描仓库所有非二进制文本文件。

## 4. 元数据与字段策略

| 项目 | 要求 |
| --- | --- |
| `description` | 一行、简洁准确、非空；本仓库必填（校验器 `META001` 为 error，现代官方 CI 也会检查） |
| `homepage` | 官方项目主页/仓库 URL；不要用第三方下载站或短链 |
| `license` | 必填；优先 SPDX；未知时使用 `Unknown` 并附许可证 URL；不要根据猜测填 SPDX |
| `version` | 上游正式版本号；不要用 `nightly` 绕过 hash（除非包本身确实是 nightly 且明确说明） |
| `url` | 官方、版本化、可复现的直接下载地址；优先 HTTPS |
| `hash` | 新包默认每个 URL 必须有 SHA256（64 位小写十六进制）；数量与 URL 对齐 |
| `autoupdate` / `checkver` | 新包默认同时提供；如果上游确实不提供可用版本源，在 `##` 中写明例外原因 |
| `notes` | 仅放必要使用提示，保持简短 |

关于自动更新例外：当前仓库已有部分历史 manifest 缺 checkver/autoupdate 或 hash，这些由校验器报告为 warning，不要求在本仓库日常改动中顺手全部修复；但**新增 manifest 必须在 `--strict` 下无任何 warning**，历史包在你负责更新时也应尽量补齐。

## 5. 打包策略：便携、最小权限

按优先级选择实现方式：

1. **便携 zip / tar / 7z**：`extract_dir` 去掉顶层目录，`bin` 暴露 CLI，GUI 程序加 `shortcuts`，配置放 `persist`。
2. **单文件便携 exe**：直接 `url` + `hash` + `bin` / `shortcuts`。
3. **可被 7-Zip 解包的安装器**：通过 `#/dl.7z` 等重命名后解压，避免运行安装器。
4. **MSI**：不写废弃的 `msi` 字段，按压缩包提取内容（官方推荐的新方式）。
5. 以上都不可行时才使用 `installer` / `uninstaller` 运行安装器，并且：
   - 安装到 `$dir` 而不是 `Program Files`；
   - 不需要管理员/UAC（Scoop 默认按用户安装）；
   - 使用官方支持的静默参数，并测试卸载；
   - 不随意写系统级注册表、服务、计划任务或系统 PATH。

其他约定：

- 能用 `bin` shim 解决的不加 `env_add_path`；
- CLI 工具不需要 `shortcuts`；不接收命令行参数的纯 GUI 程序不需要 `bin`；
- 需要跨升级保留的数据用 `persist`，默认卸载保留、用户用 `-p` 清除；
- 持久化文件类型时在 `pre_install` 创建文件（原因见 [manifest-guide.md](manifest-guide.md)）；
- 依赖只声明真正的运行时依赖；不要构造复杂版本约束；
- `##` 可以解释非标准决策（如为何需要 `pre_install`、为何无法自动更新）。

## 6. 安全约束

- 仅从上游官方渠道下载，不把来源不明的二进制、校验和或脚本放进 manifest。
- 哈希必须验证：优先使用上游签名文件/校验和文件/GitHub Release digest；用 `checkhashes -Update` 覆盖前确认变更是上游真实发布导致，而非中间人/账户被接管。
- 编写 manifest 时**不要执行下载的文件**：用 `probe url` 或 7-Zip 等静态检查目录结构和内容；需要运行安装器验证时，在隔离的 Windows 测试环境/虚拟机中操作。
- 审查 `pre_install`/`post_install`/`pre_uninstall`/`post_uninstall`、`installer.script`、`uninstaller.script`、`checkver.script`：它们是任意 PowerShell 代码，保持最小必要，不包含下载执行、提权、修改安全设置、读取凭据等行为。
- 不在 manifest、脚本、日志或提交中写入 token、密码、私有 URL 凭据。
- 修改系统状态（注册表、文件关联、PATH、服务）应只在确有必要时进行，并确保卸载逻辑能清理。
- 不绕过许可证：manifest 指向官方发布物，不重新分发闭源/商业软件；许可证不明确时使用 `Unknown` 并附上游说明。

## 7. 提交与协作

- 保持一次变更聚焦一个 manifest（及其辅助文件）。
- 提交信息 / PR 标题参考官方格式：
  - 新增：`<app>: Add version <version>`，例如 `mytool: Add version 1.2.3`
  - 更新：`<app>@<version>: <简短说明>`，例如 `mytool@1.2.3: Fix moved urls`
  - 多个相关包：`<app-group>(*): <简短说明>`，例如 `uutils-(*): Update homepage`
  - 维护：`(chore): <简短说明>`
- 自动更新已经能完成版本升级时，不要只手工改版本号；若必须手动升级，同时确认/修复 `checkver` 与 `autoupdate`。
- 不提交无关格式化改动；diff 应清晰易审。

## 8. 完成前的验收门槛

新增/修改 manifest 后按以下顺序检查：

1. **静态校验（新包必须 `--strict` 零问题）**

   ```powershell
   python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate --strict bucket/<app>.json
   ```

2. **Windows 官方工具检查**（有 Scoop 环境时）

   ```powershell
   .\bin\formatjson.ps1 <app>
   .\bin\checkurls.ps1 <app>
   .\bin\checkhashes.ps1 <app>
   .\bin\checkver.ps1 <app>
   ```

3. **真实安装测试（Windows）**：按 [testing-and-troubleshooting.md](testing-and-troubleshooting.md) 的 E2E 清单确认安装、运行、快捷方式/命令、持久化、升级、卸载。
4. **仓库检查**：`git diff --check`；确认新文件是 UTF-8 无 BOM、CRLF、末尾换行。
5. **Skills/脚本文档自身修改**：运行

   ```powershell
   python -m unittest discover -s .agents/skills/scoop-bucket/scripts/tests -p "test_*.py"
   python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate
   ```

在总结里明确说明哪些检查已运行、哪些因为当前不是 Windows 环境而未运行；不要把静态校验说成已完成真实安装测试。
