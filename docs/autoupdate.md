# checkver、autoupdate 与 hash 提取

`checkver` 负责从上游发现最新版本，`autoupdate` 描述拿到新版本后如何重写 manifest 中的 URL、hash、版本化目录等字段。二者配合仓库里的 Excavator 工作流，可以让 bucket 自动跟进上游发布。

本文基于官方 Wiki 的 [App Manifest Autoupdate](https://github.com/ScoopInstaller/Scoop/wiki/App-Manifest-Autoupdate)、当前 `schema.json` 以及 `lib/autoupdate.ps1` 的实现整理。最后核对日期：2026-12-16。

## 1. 在本仓库中使用

Windows 上安装好 Scoop 后，仓库的 `bin/` 包装脚本会自动定位 `SCOOP_HOME`，并指向本仓库的 `bucket/`：

```powershell
# 检查单个 app / 全部 app
.\bin\checkver.ps1 <app>
.\bin\checkver.ps1 '*'

# 自动更新单个 app（或全部）
.\bin\checkver.ps1 <app> -Update

# 强制重新生成 URL/hash 等字段，即使版本没有变化
.\bin\checkver.ps1 <app> -ForceUpdate

# 指定版本
.\bin\checkver.ps1 <app> -Update -Version 1.2.3
```

其他常用参数：

- `-SkipUpdated`：只列出落后于上游的 manifest。
- `-Dir <dir>`：指定 manifest 目录；不指定时为本仓库 `bucket/`。
- 调试时可执行 `scoop config debug $true`，再运行 `checkver.ps1` 查看 URL、正则和 hash 提取过程。
- 如果只想校验已有 manifest 的哈希，不升级版本：`.\bin\checkhashes.ps1 <app>`。

`checkver.ps1` 只是维护工具：更新文件后要自己检查 diff、运行校验并在 Windows 上安装测试，然后再提交、推送，用户端运行 `scoop update` 才会看到新仓库内容。

## 2. `checkver` 的写法

### 2.1 字符串正则：从 `homepage` 匹配

```json
"checkver": "Version ([\\d.]+)"
```

Scoop 请求 `homepage` 的页面内容，使用该正则寻找版本号。注意 JSON 字符串中的反斜杠需要写成 `\\`。

### 2.2 GitHub Release

```json
"homepage": "https://github.com/owner/repo",
"checkver": "github"
```

字符串 `"github"` 是特例：从 `homepage` 对应的 GitHub 仓库寻找最新 release。官方 Wiki 说明它会匹配 release tag 中的版本（`/releases/tag/(?:v|V)?([\d.]+)`），并**忽略 prerelease**。

主页和仓库不是同一个地址时，用对象形式：

```json
"checkver": {
    "github": "https://github.com/owner/repo"
}
```

### 2.3 自定义 URL + 正则

```json
"checkver": {
    "url": "https://example.com/download.html",
    "regex": "Latest version:\\s*v?([\\d.]+)"
}
```

### 2.4 JSONPath / XPath

从 JSON 接口提取版本：

```json
"checkver": {
    "url": "https://example.com/api/latest.json",
    "jsonpath": "$.latest.version"
}
```

JSONPath + 正则组合时，先用 JSONPath 取出字符串，再用正则从中捕获版本：

```json
"checkver": {
    "url": "https://example.com/versions.json",
    "jsonpath": "$.stable",
    "regex": "v([\\d.]+)"
}
```

XPath 示例：

```json
"checkver": {
    "url": "https://example.com/feed.xml",
    "xpath": "//release/@version"
}
```

`jsonpath` 可简写为 `jp`，`regex` 可简写为 `re`；结构均以当前 schema 为准。

### 2.5 反向匹配、替换与捕获组

```json
"checkver": {
    "url": "https://example.com/downloads/",
    "regex": "tool-r(?<version>[\\d]+)-(?<commit>[a-fA-F0-9]{7})\\.exe",
    "reverse": true
}
```

- `reverse: true`：匹配最后一个而不是第一个结果（适合列表页中最新版本可能不在最前面的情况）。
- `replace`：用捕获组重新组合最终版本；`replace` 里用 `${1}`、`${name}` 这类形式引用捕获组，而 `autoupdate` 里用 `$match1`、`$matchName`。例如：

  ```json
  "checkver": {
      "url": "https://example.com/builds/",
      "regex": "(\\d+)-(\\d+)-(\\d+)[\\s\\S]*?(?<sha>[0-9a-f]{40})",
      "replace": "0.${1}.${2}.${3}"
  }
  ```

  此时 `autoupdate` 中可用的捕获变量包括 `$match1`、`$match2`、`$match3` 以及 `$matchSha`（注意 `$match` 后面的命名组首字母会大写：`$match<CapitalizedName>`）。
- `useragent`：自定义请求 User-Agent。
- `script`：字符串或数组形式的 PowerShell 脚本，用于复杂抓取/多跳页面；只能在信任且可审查的情况下使用，并注意 CI 环境可用变量。
- 命名捕获组在 Scoop/.NET 正则中用 `(?<name>...)`，不是 Python 的 `(?P<name>...)`。

## 3. `autoupdate` 的写法

`autoupdate` 依赖 `checkver` 找到版本后执行；没有 `checkver` 时自动更新无法工作。

```json
"checkver": "github",
"autoupdate": {
    "architecture": {
        "64bit": {
            "url": "https://example.com/tool-v$version-x64.zip",
            "extract_dir": "tool-v$version-x64"
        },
        "32bit": {
            "url": "https://example.com/tool-v$version-x86.zip",
            "extract_dir": "tool-v$version-x86"
        }
    },
    "hash": {
        "url": "$baseurl/SHA256SUMS.txt"
    }
}
```

- 可以放在 `autoupdate` 顶层的属性会应用到所有架构；放在 `architecture.<arch>` 下则只更新对应架构。全局的 `autoupdate.url` 可更新各架构中已有的 `url`；全局 `hash` 也可统一使用。
- 官方 Wiki 列举可更新的属性包括：`bin`、`extract_dir`、`extract_to`、`env_add_path`、`env_set`、`installer`、`license`、`notes`、`persist`、`post_install`、`psmodule`、`shortcuts`、`url`、`hash`。实际可用字段以当前 schema 的 `autoupdate` / `autoupdateArch` 定义为准。
- 只有 manifest 顶层/架构中已存在且可对应的属性才会被更新；新加的字段要么手动补到 manifest，要么让 autoupdate 同时更新。
- `autoupdate.note` 用于在更新输出中显示提示（如“请测试安装”）；它不会写入 manifest。

### 3.1 autoupdate 中可用的变量

**版本变量**（来自当前版本号）：

| 变量 | 示例（版本 `3.7.1-rc1`） | 说明 |
| --- | --- | --- |
| `$version` | `3.7.1-rc1` | 完整版本号 |
| `$dotVersion` | `3.7.1.rc1` | 把 `_`/`-`/`.` 统一替换为 `.` |
| `$underscoreVersion` | `3_7_1_rc1` | 统一替换为 `_` |
| `$dashVersion` | `3-7-1-rc1` | 统一替换为 `-` |
| `$cleanVersion` | `371rc1` | 去掉 `.`、`_`、`-` |
| `$majorVersion` / `$minorVersion` / `$patchVersion` / `$buildVersion` | `3` / `7` / `1` / 空 | 版本号按点拆分 |
| `$preReleaseVersion` | `rc1` | 最后一个 `-` 之后的部分 |
| `$matchHead` | `3.7.1` | 版本开头前 2–3 段数字 |
| `$matchTail` | `-rc1` | 剩余后缀 |
| `$match1`, `$matchName` | 捕获组内容 | 来自 `checkver.regex` 的捕获组 |

**URL 变量**（`hash.url` 和 `hash.regex`/`hash.find` 中）：

| 变量 | 含义 |
| --- | --- |
| `$url` | 去掉 `#/dl.7z` 之类片段后的 autoupdate URL |
| `$baseurl` | 去掉文件名和片段后的目录 URL |
| `$basename` | URL 中的文件名（忽略 `#/...` 片段） |
| `$urlNoExt` | 去掉扩展名的 `$url` |
| `$basenameNoExt` | 去掉扩展名的 `$basename` |

**hash 正则变量**（`autoupdate.hash.find` / `regex`）：

- `$md5` = `([a-fA-F0-9]{32})`
- `$sha1` = `([a-fA-F0-9]{40})`
- `$sha256` = `([a-fA-F0-9]{64})`
- `$sha512` = `([a-fA-F0-9]{128})`
- `$checksum` = `([a-fA-F0-9]{32,128})`
- `$base64` = Base64 编码校验和

捕获变量和版本变量可用于 URL 等属性；hash 的 `url` 支持捕获变量、版本变量和 URL 变量，而 `hash` 自身通过专门的提取配置获取值。

## 4. hash 提取方式

不写 `autoupdate.hash` 时，Scoop 会下载新版本资产并在本地计算 SHA256（最慢但可用，作为兜底）。如果上游提供校验文件、API 签名或 Release digest，优先显式配置：

### 4.1 纯文本 / 网页（`extract`，默认）

```json
"hash": {
    "url": "$baseurl/SHA256SUMS.txt"
}
```

默认内置正则可识别两种常见格式：

- 单独一行 32–128 位十六进制哈希；
- `<hash>  <filename>`（含 `*filename` 等常见变体）。

自定义提取用 `find` 或 `regex`：

```json
"hash": {
    "url": "$baseurl/hashes.txt",
    "find": "SHA256\\($basename\\)=\\s+([a-fA-F\\d]{64})"
}
```

### 4.2 JSON（`mode: json`）

```json
"hash": {
    "mode": "json",
    "url": "$baseurl/hashes.json",
    "jsonpath": "$.files['$basename'].sha256"
}
```

`jsonpath` 可简写为 `jp`。

### 4.3 XML（`mode: xpath`）

```json
"hash": {
    "mode": "xpath",
    "url": "https://example.com/checksums.xml",
    "xpath": "/checksums/file[@name=\"$basename\"]/sha256"
}
```

### 4.4 RDF（`mode: rdf`）

```json
"hash": {
    "mode": "rdf",
    "url": "https://example.com/digests.rdf"
}
```

### 4.5 Metalink（`mode: metalink`）

```json
"hash": {
    "mode": "metalink"
}
```

先尝试读取下载 URL 的响应头 Digest，再尝试 `$url.meta4`。

### 4.6 GitHub Release digest（`github` / 自动）

当前 schema 与 `lib/autoupdate.ps1` 支持 `hash.mode` 为 `github`。当 autoupdate 的下载 URL 是 GitHub release 资产链接（`https://github.com/<owner>/<repo>/releases/download/...`）且没有显式 `hash.url` 时，Scoop 会自动选择该模式，通过 GitHub Releases API 查找对应资产的 `digest`（`sha256:...`）。

这是当前实现中推荐的 GitHub Release hash 方式（Wiki 页面未收录该模式）；如遇到 API rate limit，可按 Scoop 配置提供 GitHub token。

### 4.7 自动识别的 SourceForge / FossHub

当下载 URL 匹配 SourceForge 或 FossHub 的 URL 规则且没有显式 `hash.url` 时，Scoop 会自动使用内置提取规则。对普通上游不要依赖这种猜测，显式配置更可读。

### 4.8 显式要求下载（`mode: download`）

schema 允许 `"mode": "download"`，对应“无法从上游提取 hash 时下载后本地计算”的兜底路径。大多数情况下省略 `hash` 或设置 `hash.url` 让 Scoop 自动回退即可；只有需要明确表达意图时写 `download`。

### 4.9 多个 URL 与数组形式

当 manifest 有多个 URL 时，`autoupdate.hash` 可以是对象数组，按顺序对应各 URL；如果提供的提取配置数量少于 URL 数量，Scoop 会复用最后一个提取配置（`HashHelper` 行为）。为了可维护性，建议尽量为每个 URL 明确配置对应校验来源。

## 5. 测试自动更新

1. 先运行普通检查：

   ```powershell
   .\bin\checkver.ps1 <app>
   ```

2. 想验证 autoupdate 真的能更新字段时，可以先把 manifest 的 `version` 临时改成一个较低的旧版本，然后强制更新：

   ```powershell
   .\bin\checkver.ps1 <app> -Update -ForceUpdate
   git diff bucket/<app>.json
   ```

   或者不修改当前 manifest，直接查看 `checkver.ps1` 输出的计划值。调试时再打开 `scoop config debug $true`。

3. 重点检查 diff：
   - `version` 是否等于上游最新正式版本；
   - 各架构 `url` 是否正确、没有 404；
   - `hash` 是否来自校验文件或 GitHub digest，且与下载文件一致（运行 `.\bin\checkhashes.ps1 <app>`）；
   - `extract_dir`、`bin`、`shortcuts` 等版本相关字段是否同步更新；
   - 没有意外改动无关字段或格式（CRLF/4 空格）。
4. 在 Windows 上安装新版本、升级旧版本并卸载验证。
5. 没有 `autoupdate` 的包可先运行 `.\bin\missing-checkver.ps1` 找出；确实没有稳定上游版本线索时，在 `##` 写明原因。

## 6. 常见问题

| 现象 | 可能原因与处理 |
| --- | --- |
| `checkver` 找不到新版本 | GitHub 仓库只发 draft/prerelease；改为正式 release 或用自定义 URL/API；检查首页是否变更、tag 前缀是否变化；用 `-ForceUpdate` 和 debug 输出检查正则 |
| 匹配到了旧版本 | 网页有多个匹配；调整正则或加 `reverse: true`；确认没有匹配到 changelog/旧版本列表 |
| `autoupdate` URL 正确但 hash 提取失败 | 校验文件名/格式变化；用 `probe url` 查看校验文件内容；调整 `$baseurl`/regex；GitHub Release 可依赖 API digest 或检查 rate limit |
| `extract_dir` 更新后不存在 | 上游改变压缩包结构或命名模板；修正 autoupdate 模板并更新当前 manifest |
| 发布页有多个架构资产但只更新了一个 | `autoupdate.architecture` 缺少对应架构，或 manifest 里 URL 不在对应架构下 |
| `autoupdate` 没有更新某属性 | 该属性不在 autoupdate 支持字段中，或只在 manifest 中存在但未在 autoupdate 中声明 |
| hash 每次都不一致 | 上游使用可变 URL（分支归档、latest 地址）或返回动态内容；应固定到不可变版本/commit 资产 |
| 更新后破坏用户 persist 数据 | 新版本修改了持久化路径/格式；检查 `persist` 与 `pre_install` 迁移逻辑 |
