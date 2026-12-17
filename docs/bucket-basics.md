# Bucket 基础与本地工作流

## 1. bucket、app 与 manifest

- **bucket**：一个 Git 仓库，内部存放若干 JSON **app manifest**。Scoop 官方默认提供 `main`，并可添加 `extras`、`versions` 等已知 bucket 或任意自定义 bucket。
- **app**：Scoop 安装和管理的独立程序单元，通常对应一个 manifest 文件。`bucket/<app>.json` 的文件名（去掉 `.json`）就是安装时使用的 app 名，例如 `bucket/nyaru.json` 对应 `scoop install nyaru`。
- **manifest**：描述版本、下载地址、哈希、解压方式、入口程序、快捷方式、持久化数据以及自动更新方式等的 JSON 文件。

本仓库通过以下方式注册给用户：

```powershell
scoop bucket add mirai https://github.com/nyable/mirai-bucket
```

添加后，Scoop 会把仓库克隆到 `~/scoop/buckets/mirai`（或 `%SCOOP%` 对应的目录），用户通过 `mirai/<app>` 显式指定来源：

```powershell
scoop bucket list
scoop search nyaru
scoop install mirai/nyaru
scoop update                     # 更新 Scoop 和所有 bucket 的 Git 仓库
scoop status                     # 查看已安装 app 是否有新版本
scoop update mirai/nyaru         # 更新单个 app
```

如果希望被 [Scoop Directory](https://github.com/rasa/scoop-directory) / scoop.sh 收录，可在 GitHub 仓库添加 `scoop-bucket` topic。

## 2. 本仓库目录约定

```text
bucket/                       当前可安装的 manifest，文件名 <app>.json
deprecated/                   已下架 manifest；从 bucket/ 移入，不再作为新安装来源
scripts/                      应用辅助文件，按 scripts/<app>/ 分目录存放 .reg/.ps1 等
bin/                          委托给 Scoop 官方工具的 PowerShell 包装脚本
docs/                         维护文档
.agents/skills/scoop-bucket/  项目级 Agent Skill、校验脚本、模板与固定版 schema
.github/                      CI、Excavator、issue/PR 处理工作流
```

几个容易混淆的点：

- **`scripts/` 不是 bucket 工具目录**。官方 bucket 约定用 `scripts/<app>/` 存放某个软件安装脚本需要的辅助文件（例如文件关联 `.reg`、自定义 PowerShell 脚本）。manifest 的 `pre_install`/`post_install` 里可以通过 `$bucketsdir\<bucket-name>\scripts\<app>\...` 访问；本仓库注册名为 `mirai` 时路径为 `$bucketsdir\mirai\scripts\<app>\...`。如果用户以其他名字添加 bucket，硬编码的 bucket 名会失效，因此优先把脚本内联或明确约束 bucket 名。
- **`bin/` 是仓库维护工具**，和 app 安装目录里的 `bin/` 字段无关。这里放的是调用 `$SCOOP_HOME/bin/*.ps1` 的薄包装。
- **`deprecated/` 中的 JSON 不会被搜索和安装**。当前 `Get-Manifest` 在 app 已安装的情况下会回退查找 deprecated manifest 以支持卸载，但新安装不会选中它。
- `scripts/.gitkeep` 与 `deprecated/.gitkeep` 只是占位说明；目录里第一次放真实文件时可以删除对应 `.gitkeep`（非必需）。

## 3. Scoop 安装后的目录布局

默认按用户安装，不需要管理员权限：

| 路径 | 用途 |
| --- | --- |
| `%USERPROFILE%\scoop`（可用 `%SCOOP%` 覆盖） | 当前用户 Scoop 根目录 |
| `%ProgramData%\scoop`（可用 `%SCOOP_GLOBAL%` 覆盖） | `--global` 全局安装根目录，需要管理员权限 |
| `...\apps\<app>\<version>` | 实际版本目录 |
| `...\apps\<app>\current` | 指向当前启用版本的目录 junction |
| `...\buckets\<bucket>` | bucket 的 Git 克隆 |
| `...\cache` | 下载缓存 |
| `...\persist\<app>` | manifest `persist` 字段对应的持久化目录 `$persist_dir` |
| `...\shims` | 加入 PATH 的 shim 包装器 |
| `...\modules` | `psmodule` 安装的 PowerShell 模块链接 |
| `%USERPROFILE%\.config\scoop` | Scoop 配置文件目录 |

`current` 是一个目录 junction，指向真实版本目录。这样升级后，凡是指向 `current` 的快捷方式、配置路径或环境变量都不需要跟着版本号变化。写 manifest 时也应优先让程序使用相对路径或 `current` 路径，而不是把具体版本号硬编码进外部配置。

全局安装（`scoop install --global ...`）会写入 `%ProgramData%\scoop` 并修改系统级 PATH/环境变量，因此需要管理员权限。自定义 bucket 的 manifest 默认应能在普通用户权限下工作，不要无故要求提权。

## 4. 本地开发与测试方式

### 4.1 只测试 manifest 本身

在 Windows 仓库根目录下，可以直接安装本地 manifest：

```powershell
scoop install .\bucket\<app>.json
```

这适合快速验证下载、解压、`bin`、快捷方式等行为。注意它不会像正式 bucket 安装那样完整模拟 bucket 路径和 Git 克隆。

### 4.2 作为本地 bucket 测试

需要测试 `$bucketsdir\<name>\...`、Git 仓库状态或 `scoop bucket` 集成时，把本地仓库注册成一个开发 bucket：

```powershell
# scoop bucket add 本质上是 git clone，因此先把待测改动提交到本地 Git 仓库
scoop bucket add mirai-dev C:\path\to\mirai-bucket
scoop install mirai-dev/<app>
scoop uninstall mirai-dev/<app>
scoop bucket rm mirai-dev
```

注意 `$bucketsdir\<bucket>\...` 使用的是注册时传入的 bucket 名：如果 manifest 硬编码了 `$bucketsdir\mirai\scripts\...`，用 `mirai-dev` 测试会访问不到。此时应临时在真实 `mirai` 名称下验证，或先确认脚本路径没有硬编码 bucket 名。

### 4.3 验证层级

| 层级 | 运行环境 | 检查内容 |
| --- | --- | --- |
| 静态校验 | Linux / WSL / Windows 任意有 Python 3 的环境 | JSON 语法、官方 schema、格式、字段顺序、hash 数量、checkver/autoupdate 是否齐全 |
| 上游探查 | 任意有 Python 3 的环境 | GitHub release、许可证、资产、下载 URL、SHA256、压缩包目录结构（不执行文件） |
| 官方脚本 | Windows + Scoop | `formatjson`、`checkurls`、`checkhashes`、`checkver`、Pester 测试 |
| 真实安装 | Windows + Scoop | 安装、启动、命令、快捷方式、环境变量、持久化、升级、卸载 |
| CI | GitHub Actions `ubuntu-latest` + `windows-latest` | Linux 运行离线校验器及单元测试，Windows 运行 Pester/schema/文件格式测试（见下节） |

静态校验通过不等于 manifest 可用，最终必须在 Windows 上做真实安装测试。

## 5. 新增、更新与废弃流程

### 新增

1. 调研上游并确认许可证、稳定发布日期、资产命名、各架构 URL、校验和、目录结构、入口程序、配置/数据持久化需求。
2. 编写 `bucket/<app>.json`，优先采用便携解压方案，按规范设置字段顺序与 `checkver`/`autoupdate`。
3. 运行离线校验和 Windows 实测，补齐或说明自动更新例外。
4. 提交变更并更新文档/索引（如有）。

### 更新

1. 优先让自动更新完成：Windows 下运行 `.\bin\checkver.ps1 <app>` 查看，再运行 `.\bin\checkver.ps1 <app> -Update`。`-f` 用于强制重新生成 URL/hash。
2. 对比更新后的 `url`、`hash`、`extract_dir`、`bin`、`shortcuts` 等字段是否仍与上游一致；上游改了压缩包结构或资产名时，`autoupdate` 只能更新文本模板，不能自动修复布局变化。
3. 只改版本号不算完成更新：必须验证下载链接、哈希和安装行为。官方主 bucket 一般不接受纯版本号 PR，本个人 bucket 也建议通过 `checkver`/`autoupdate` 保持一致。
4. 如果上游没有可用的版本来源，在 manifest 的 `##` 中写明原因，并按 [autoupdate.md](autoupdate.md) 评估手动更新流程。

### 废弃

1. 使用 `git mv bucket/<app>.json deprecated/<app>.json` 移动 manifest。
2. 检查是否有其他 manifest 的 `depends` 或 `suggest` 引用了它；如有，先解除或替换依赖。
3. 确认不再有 `bucket/` 中的同名 manifest；必要时在提交说明中写明废弃原因和替代包。
4. 已安装用户卸载仍可依赖已保存的安装信息或 deprecated 回退；`deprecated/` 不作为新安装来源。

## 6. 仓库内 PowerShell 工具

Windows 上需要 Scoop 已安装，且通常会自动通过 `scoop prefix scoop` 找到 `SCOOP_HOME`：

| 脚本 | 委托对象 | 用途 |
| --- | --- | --- |
| `bin/formatjson.ps1` | `bin/formatjson.ps1` | 将 manifest 排成 4 空格 JSON（可传 `<app>`，默认全部 `*`） |
| `bin/checkurls.ps1` | `bin/checkurls.ps1` | 检查 manifest URL 是否可访问 |
| `bin/checkhashes.ps1` | `bin/checkhashes.ps1` | 下载并核对 hash；`-Update` 会写回实际哈希 |
| `bin/checkver.ps1` | `bin/checkver.ps1` | 检查版本；`-Update` 自动更新 manifest |
| `bin/missing-checkver.ps1` | `bin/missing-checkver.ps1` | 列出缺少 checkver 的 manifest |
| `bin/test.ps1` | Pester | 运行仓库测试 |
| `bin/auto-pr.ps1` | `bin/auto-pr.ps1` | 自动提交 PR；目前仍保留模板占位符 `<username>/<bucketname>:main`，未配置前不要依赖 |

示例：

```powershell
.\bin\formatjson.ps1 <app>
.\bin\checkurls.ps1 <app>
.\bin\checkhashes.ps1 <app>
.\bin\checkver.ps1 <app>
.\bin\checkver.ps1 <app> -Update
```

### 当前 CI 现状

工作流已与当前官方 `ScoopInstaller/BucketTemplate` 对齐：Actions 固定到具体版本/SHA，各工作流声明最小权限，Pester 5 / BuildHelpers 测试在 `windows-latest` 的 `powershell` 与 `pwsh` 双 shell 上运行，并新增 `ubuntu-latest` 任务执行 Python 离线校验器（`--strict`）及校验器单元测试。`bin/auto-pr.ps1` 仍保留模板占位符 `<username>/<bucketname>:main`，使用前需要自行填写或通过参数传入 upstream。

官方 `Scoop-00File.Tests.ps1` 会扫描仓库非二进制文本文件，要求：无 UTF-8 BOM、以换行结尾、统一 CRLF（YAML 除外）、无行尾空格、缩进不使用 tab。因此新增 `docs/`、skill、Python 脚本等文件也必须保持 CRLF（详见 [conventions.md](conventions.md)）。
