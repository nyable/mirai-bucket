# 软件包维护工作流

本文件是 `SKILL.md` 的展开版，覆盖新增、更新、修复、废弃和审计。开始前先定位仓库根目录并确认工作树状态；不要覆盖用户未提交的无关改动。

## 1. 新增软件包

### 1.1 收集事实（证据清单）

| 需要确认的事实 | 获取方式 |
| --- | --- |
| 官方主页/仓库 | 用户提供或软件官网；只接受官方来源 |
| 最新稳定版本 | `probe github owner/repo`；有 `v` 前缀时记录去前缀后的版本；预发布版本默认不用 |
| 许可证 | `probe github` 输出；为 `null`/`NOASSERTION` 时读取仓库 LICENSE 文件确认 SPDX，拿不准用 `Unknown` + 许可证 URL |
| 资产与架构 | `probe github` 的资产列表；确认 32bit/64bit/arm64 是否有独立资产，不能拿一个包冒充全部架构 |
| 下载 URL 与保存文件名 | 资产 `browser_download_url`；`probe url` 验证可达与实际文件名 |
| 校验和 | GitHub API `sha256` digest、上游 checksum 文件/API、release notes；都没有则明确记录“只能让 Scoop 下载后本地计算” |
| 内容结构 | `probe url` 输出的顶层目录、`suggested_extract_dir`、候选入口；7z/msi 需有 7z 才能检查 |
| 运行入口 | 哪些是可执行文件/脚本，是否需要固定参数或别名，GUI 是否需要快捷方式 |
| 配置/数据持久化 | 是否在安装目录写配置/数据库；目录还是单文件；是否需要 `pre_install` 创建文件 |
| 安装器行为 | 优先便携解包；否则确认官方静默参数、目标目录、是否 UAC、卸载方式 |

如果关键事实缺失，先停下并说明缺什么；不要用占位 URL、猜测的 hash 或猜测的 `extract_dir` 交付。

### 1.2 选择方案

1. **归档（zip/tar/7z）**：单根目录用 `extract_dir` 去掉；CLI 用 `bin`；GUI 用 `shortcuts`；配置放 `persist`。
2. **单文件便携 exe**：直接 `bin`/`shortcuts`。
3. **安装器但可被 7-Zip 打开**：用 `#/dl.7z` 之类片段重命名后自动解压；先验证压缩包内容与解压后的布局，不要盲目标记。
4. **MSI**：不写 `msi` 字段；按可提取归档处理（`extract_dir`/`bin` 等），验证提取内容；有安装器专属逻辑时才写 `installer`/`uninstaller`。
5. **必须运行安装器**：用 `installer`（`file`/`args`/`script`/`keep`）并尽量提供 `uninstaller`；确保静默、按用户安装到 `$dir`、不需要管理员；在 Windows 实测。

### 1.3 自动更新

- GitHub Release 常规资产：`"checkver": "github"`（前提是 homepage 为仓库 URL）或 `checkver.github` 对象；`autoupdate.architecture.<arch>.url` 用 `$version` 模板。
- 非 GitHub 或特殊版本格式：`checkver` 用 `url` + `regex` / `jsonpath` / `xpath` / `reverse` / `replace` / 捕获组；`autoupdate` 引用 `$matchName`/`$version`。
- hash：上游有 `SHA256SUMS` 等文件时写 `autoupdate.hash.url`；GitHub Release 链接可依赖当前实现自动使用 API digest；都没有则让 hash 缺省回退本地下载（这是可接受的兜底，不是首选）。
- `extract_dir`、`bin`、`shortcuts` 若含版本号或资产名变化，必须一并放进 `autoupdate`。
- 把例外原因写进 `##` 注释，例如 `"##": "Upstream does not publish versioned releases; update manually."`。

### 1.4 写入与校验

1. 创建 `bucket/<app>.json`，参照 `assets/manifest-template.json` 和 `references/manifest-patterns.md`。
2. 运行：
   ```powershell
   python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate --strict bucket/<app>.json
   ```
   新包必须 0 error、0 warning。
3. 校验文件格式（CRLF、无 BOM、末尾换行）；`validate` 已覆盖这些项。
4. Windows 下执行 `references/verification.md` 的清单，或明确说明未执行。

## 2. 更新已有软件包

1. 阅读现有 `bucket/<app>.json` 和它最近的提交，确认当前 `checkver`/`autoupdate` 结构。若 manifest 不存在但 `deprecated/` 有同名文件，先向用户确认是恢复还是新建。
2. 在 Windows 上优先自动更新：
   ```powershell
   .\bin\checkver.ps1 <app>
   .\bin\checkver.ps1 <app> -Update
   ```
   需要强制重算 URL/hash 时加 `-ForceUpdate`；不要同时盲目改版本号和自动更新字段。
3. 检查 `git diff`：
   - 版本、URL、hash 与上游最新正式 release 匹配；
   - 资产命名/压缩包布局变化时，手动修正 manifest 与 `autoupdate` 模板；
   - 没有误改无关字段、没有把 CRLF 换成 LF。
4. 如果自动更新缺失或已损坏：根据上游来源补 `checkver`/`autoupdate`，并在 Windows 上强制更新测试（可临时把 version 调低验证）。确实无版本源时在 `##` 写明原因。
5. 如果只能手动更新（自动更新暂不可用）：**不要只改 `version`**；逐一核对/更新每个架构的 URL、hash、版本化路径和快捷方式目标，并记录为什么手动更新。
6. 运行 `validate`（更新后的包尽量 `--strict` 清零；若只改版本也要做到不新增 warning）、`checkhashes`/`checkurls` 和 Windows 安装/升级/卸载测试。
7. 提交说明中使用类似 `<app>@<version>: Update to version <version>` 的格式。

## 3. 修复问题

1. 明确用户报告的症状：安装失败、404、hash 不符、解压失败、shim 不存在、快捷方式无效、持久化异常、更新失败、权限/UAC 等。
2. 用证据复现/定位：
   - URL/hash：`probe url`、`checkurls`、`checkhashes`；
   - 归档结构：`probe url` 或 7z 列表；
   - 自动更新：debug 模式、`checkver`；
   - 安装/脚本：Windows 上逐步安装并读取 Scoop 输出。
3. 做最小修复；不要用 `checkhashes -Update` 直接覆盖未知来源的 hash，除非已确认上游确实重新发布了该版本。
4. 重新运行静态校验与相关 Windows 验证，并在总结里说明根因和修复。

## 4. 废弃软件包

1. 确认用户意图是“下架/废弃”而不是更新/改名。
2. 搜索引用：
   ```powershell
   git grep -n '"<app>"' -- bucket
   ```
   特别检查其他 manifest 的 `depends`/`suggest`。
3. 用 `git mv bucket/<app>.json deprecated/<app>.json`；如目录中只有 `.gitkeep` 可保留或删除（不强制）。
4. 不要删除 `scripts/<app>/` 辅助文件，除非用户明确要求且没有其他引用；历史 manifest 可能仍需要它来卸载。
5. 运行 `validate` 检查剩余 manifest；提交说明写明废弃原因和替代包（如有）。

## 5. 审计 bucket

- 全量静态审计：
  ```powershell
  python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate
  python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate --strict
  ```
- 默认模式返回 0 只表示没有静态 error；`--strict` 会把 warning 当作失败。历史基线 warning 不应在无指令时批量“修复”，但应在报告中按文件列出。
- 审计报告分为：确定错误（schema/格式/哈希数量）、规范性警告（字段顺序、缺 hash、缺自动更新）、需要联网/Windows 才能确认的风险（URL 可用性、实际安装、许可证、上游哈希来源）。
- 用户要求批量修复时，逐包验证并保留可回滚的独立改动；不要把自动更新和格式修复混成不可审查的大 diff。

## 6. 决策速查

| 情况 | 决策 |
| --- | --- |
| 只有 32 位下载 | 顶层 `url`/`hash`，可省略 `architecture` |
| 有 64 位或 arm64 下载 | 使用 `architecture`，各架构独立 URL/hash |
| 单根目录归档 | `extract_dir` 填该目录名 |
| 归档内是多个顶层文件 | 不设 `extract_dir`；用 `bin`/`shortcuts` 指向相对路径 |
| 持久化单个配置文件 | `pre_install` 创建默认文件，再 `persist` |
| 只有一个 bin 别名 | `"bin": [["program.exe", "alias"]]`（保留外层数组） |
| 数组只有一个字符串值 | 直接写字符串（单个别名 bin 等结构例外） |
| 不写 `_comment`/`msi` | 用 `##`；MSI 按归档提取或 `installer` 脚本 |
| 无上游 hash 文件 | 优先 GitHub API digest；最后允许本地下载兜底并在汇报中说明 |
| 上游只有 prerelease | 先问用户是否接受预发布，不要自动当稳定版 |
