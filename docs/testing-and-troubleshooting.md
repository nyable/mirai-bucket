# 测试、校验与故障排查

## 1. 离线校验脚本

入口：`.agents/skills/scoop-bucket/scripts/scoop_manifest.py`，仅使用 Python 3 标准库（建议 Python 3.9+）。在仓库根目录运行；Windows 上没有 `python` 命令时可试 `py -3`。

### 1.1 校验 manifest

```powershell
# 校验整个 bucket/（默认行为）
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate

# 校验单个文件或目录
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate bucket/<app>.json

# 新包严格模式：任何 warning 也返回非零退出码
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate --strict bucket/<app>.json

# 机器可读 JSON 输出
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate --json
```

退出码：

- `0`：没有 error；非 strict 模式下允许 warning。
- `1`：存在 error，或 strict 模式下存在 warning。
- `2`：路径不存在等调用错误。

校验规则：

| 规则 | 级别 | 含义 |
| --- | --- | --- |
| `JSON001` | error | 不是有效 UTF-8 或 JSON 语法错误 |
| `JSON002` | error | JSON 对象中存在重复键 |
| `SCHEMA001` | error | 不符合固定版本官方 `schema.json`（缺必填字段、未知字段、类型/格式/URL 数量条件等） |
| `FMT001` | error | 换行不是统一 CRLF |
| `FMT002` | error | 含 UTF-8 BOM |
| `FMT003` | error | 文件末尾缺少换行 |
| `FMT004` | error | 存在行尾空格/制表符 |
| `FMT005` | warning | 不是标准 4 空格美化 JSON（缩进、数组展开、空格等可读格式问题） |
| `FMT006` | error | 行首缩进含 tab |
| `META001` | error | 缺少 `description` 或为空 |
| `STYLE001` | warning | 顶层字段顺序不符合推荐顺序 |
| `STYLE002` | warning | 字符串字段用了单元素数组（或 `installer.args/script` 等单元素数组） |
| `STYLE003` | warning | 使用了已废弃的 `_comment`，应改用 `##` |
| `HASH001` | warning | 存在下载 URL 但没有对应 hash（`nightly` 版本跳过此检查） |
| `HASH002` | error | URL 数量与 hash 数量不一致（含架构回退到顶层 hash 的情况） |
| `AUTO001` | warning | 缺少 `checkver` 和/或 `autoupdate`（`nightly` 版本跳过） |

说明：

- `SCHEMA001` 使用固定版本的官方 schema 做离线子集校验，涵盖 schema 中使用的 `$ref`、`anyOf`/`oneOf`、`if/then`、`pattern`、`patternProperties` 等关键字；`format: regex` 只作为注释不强制编译（Scoop 使用 .NET 正则语法，与 Python 正则存在差异）。
- 校验器只检查静态结构和仓库约定，不验证 URL 可访问性、哈希真实性或安装行为。
- 截止 2026-12-16 对当前 `bucket/` 的基线结果是 0 个 error、7 个 warning（字段顺序、缺 checkver/autoupdate、`process-explorer` 缺 hash）；这些历史问题不会阻止默认校验通过，但 `--strict` 会失败。新增 manifest 不能新增 warning。

### 1.2 自查脚本单元测试

修改校验器或探查脚本后运行：

```powershell
python -m unittest discover -s .agents/skills/scoop-bucket/scripts/tests -p "test_*.py" -v
```

测试不访问外网，使用临时文件和本地 HTTP 服务验证 schema、格式规则、hash 计数、压缩包检查与 GitHub 响应解析。

## 2. 上游探查脚本

### 2.1 GitHub release

```powershell
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe github owner/repo
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe github https://github.com/owner/repo --tag v1.2.3
```

输出仓库主页、许可证（来自 GitHub API，可能为 `null` 或 `NOASSERTION`，需去仓库确认）、是否归档、最新**非 draft/non-prerelease** release 的 tag、去掉前缀 `v` 后的版本建议、发布时间、资产列表及每个资产的下载 URL、大小、GitHub API 提供的 `sha256` digest。`--include-prerelease` 可允许预发布版本。输出只是上游事实，不会自动写 manifest。

GitHub 未认证 API 有速率限制；可设置环境变量 `GITHUB_TOKEN` 提高额度（脚本不会打印 token）。

### 2.2 下载并检查资产

```powershell
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe url https://example.com/app.zip
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe url https://example.com/app.exe#/dl.7z
```

行为：

- 下载到临时目录并计算 SHA256，退出时自动清理；
- 支持 URL `#/filename` 片段，输出实际保存文件名；
- zip/tar 用 Python 标准库只读查看条目；
- 7z/rar/msi 等在本机 PATH 有 `7z`/`7zz`/`7za` 时调用 `7z l -slt` 列出，否则只计算哈希并说明无法检查内容；
- 永远不会执行下载的文件或解压到仓库；
- `--no-inspect` 只下载算哈希；`--json` 输出机器可读结果。

脚本还会尝试推断 `extract_dir`（单一顶层目录）和列出 `.exe`/`.cmd`/`.bat`/`.ps1`/`.msi` 候选入口，但入口选择、静默安装参数、持久化哪些数据仍需人工判断。

## 3. Windows 官方工具

以下脚本需要 Windows 上已安装 Scoop（并且 `scoop` 命令可用；仓库包装脚本默认通过 `scoop prefix scoop` 定位 `SCOOP_HOME`）：

```powershell
# 格式化单个 manifest（注意：会重写文件）
.\bin\formatjson.ps1 <app>

# 检查 URL 可访问性
.\bin\checkurls.ps1 <app>

# 下载并校验哈希；-Update 会把实际哈希写回 manifest
.\bin\checkhashes.ps1 <app>
.\bin\checkhashes.ps1 <app> -Update

# 检查版本；-Update 自动更新；-ForceUpdate 强制重算
.\bin\checkver.ps1 <app>
.\bin\checkver.ps1 <app> -Update
.\bin\checkhashes.ps1 <app>   # 更新后再次核对

# 列出缺 checkver 的包
.\bin\missing-checkver.ps1

# Pester 测试（当前仓库是旧模板，依赖版本可能需与官方 Scoop 测试协调）
.\bin\test.ps1
```

注意：

- `checkhashes -Update` 会重写 manifest 的格式化结果，运行后检查 diff，确保没有破坏字段顺序/CRLF。
- 当前仓库沿用旧版 BucketTemplate：`bin/test.ps1` 声明 Pester <= 4.99，而当前官方 `Import-Bucket-Tests.ps1` 要求 Pester 5.2 / BuildHelpers 2；CI 也仍是旧 Actions 配置。Pester 失败时先区分环境依赖问题与 manifest 问题；不要把该失败当作 manifest 已通过验证。
- `bin/auto-pr.ps1` 中的 upstream 还是占位符，不要在未配置时使用。

## 4. Windows 端到端（E2E）清单

静态校验和 hash 一致不能保证软件能正常安装和运行。至少对新包或更新包做以下验证（在 Windows 测试环境，优先普通用户权限）：

- [ ] **获取 manifest**：使用本地 manifest 或提交后注册为本地 dev bucket，避免测试未推送的远程旧版本。
- [ ] **安装**：`scoop install <manifest 路径或 bucket/app>` 成功，无未预期 UAC、注册表/系统目录写入；无杀毒软件误报导致失败时先确认是否为误报再处理。
- [ ] **命令入口**：`bin` 中每个命令都能从新开的 PowerShell 中执行（`Get-Command <shim>` 与直接运行 `--version`/`--help`）。
- [ ] **GUI 入口**：每个 `shortcuts` 项名称正确、目标存在、图标可选、启动参数有效；纯 CLI 不需要快捷键。
- [ ] **环境变量**：如使用 `env_add_path`/`env_set`，确认新终端生效、路径在安装目录内；卸载后清理。
- [ ] **持久化**：修改配置/数据 → 重新安装或升级 → 确认数据保留；区分目录持久化与文件持久化（文件需在 `pre_install` 创建）。测试 `scoop uninstall <app>`（默认保留 persist）与明确知晓后果时的 `scoop uninstall -p <app>`。
- [ ] **升级**：确认 `checkver`/`autoupdate` 工作（可临时降低版本后 `checkver -u -f`）；在旧版本已安装的情况下升级，确认 `current` 切换、配置和快捷方式仍可用。
- [ ] **架构**：在可用的架构/系统上验证 `--arch` 或 ARM64 回退；检查各架构 URL/hash 没有错配。
- [ ] **卸载**：`scoop uninstall <app>` 后 shim、快捷方式、临时文件和不需要的环境变量被清理；若有 `pre_uninstall`/`post_uninstall`/`uninstaller`，确认执行结果。
- [ ] **清理**：`scoop cleanup <app>` 清理旧版本无残留问题。
- [ ] **提交前复查**：`git diff --check`，diff 只包含目标包及必要辅助文件。

## 5. 常见故障

| 现象 | 排查方向 |
| --- | --- |
| hash 校验失败 | 先不要盲目 `-Update`。确认 URL 仍指向同一上游资产、下载是否被代理/CDN 替换、上游是否重新发布同名资产；用 `probe url` 重新算 SHA256，对照上游校验文件/Release digest。确认无误后再更新 hash |
| 下载 404 / 超时 | 用 `probe url` 直接验证；检查 tag 前缀（`v` 与无 `v`）、资产名变化、URL 是否带版本号；临时网络问题重试或检查代理设置 |
| 解压后文件路径不对 | 用 `probe url` 查看压缩包顶层结构和候选可执行文件；修正 `extract_dir` 或 `#/filename` 片段；确认不是嵌套压缩包 |
| `Can't shim '...': File doesn't exist` | `bin` 路径必须相对安装目录且指向真实文件；检查 `extract_dir` 是否把目录展开正确；单个别名 shim 是否用了正确外层数组结构 |
| 安装报 doesn't support current architecture | 当前架构没有可用 `url`；检查 `architecture` 键名（`32bit`/`64bit`/`arm64`）；不要给 ARM64 配 x86 包冒充原生支持 |
| `additional property ... is not allowed` | 字段名拼错、把架构专属字段放错位置，或使用了已废弃的 `msi`；对照 `schema.json` 和 [manifest-guide.md](manifest-guide.md) |
| persist 文件变成了目录 | `persist` 处理时源文件没有在 `$dir` 中存在；在 `pre_install` 先创建该文件，`post_install` 太晚 |
| checkver 找不到新版本 | 上游只发 draft/prerelease、页面变化或正则太宽/太窄；用 `scoop config debug $true` 查看抓取内容；改用 GitHub API、JSON 接口或调整正则/reverse |
| autoupdate 的 hash 提取失败 | 校验文件 URL 或格式变了；看 `$baseurl`、`$basename` 替换后的真实地址；GitHub Release 可用内置 API digest 或配置 token；实在无校验源时允许本地下载回退，但需确认速度与网络可达 |
| 更新后 extract_dir 不存在 | 上游压缩包目录含版本号或改名；同步更新 `autoupdate.extract_dir`/URL 模板 |
| 更新后配置丢失或损坏 | 上游迁移了配置路径/格式；检查 `persist`/`pre_install` 是否需要迁移逻辑 |
| 安装器卡住、弹 UAC 或写入系统目录 | 优先改为便携解包；否则确认官方静默参数确实安装到 `$dir` 且不需要管理员；不要默认要求 `--global` |
| 应用正在运行导致更新/卸载失败 | 先关闭程序；Scoop 会检测运行中进程（除非用户显式配置忽略） |
| 杀毒软件反复拦截 | 参见官方 Wiki 的 Antivirus / Anti-Malware 说明；确认是上游程序/解包工具被误报还是 manifest 行为异常，不要用关闭安全软件作为长期方案 |
| 文件格式测试失败（CRLF/BOM/空白） | 用支持 EditorConfig 的编辑器按仓库 `.editorconfig` 保存；Pester 会检查全仓库文本文件；运行 `git diff --check`，或重新运行校验脚本 |
| Windows PowerShell 脚本语法错误 | 官方文件测试会解析 `.ps1`/`.psm1`；修改 `bin/` 或辅助脚本后运行语法检查并保持 CRLF |
