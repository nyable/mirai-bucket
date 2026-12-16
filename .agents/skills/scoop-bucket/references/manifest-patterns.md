# Manifest 模式与反模式

本文件供 Agent 快速选择字段和套用配方；完整字段行为见 `docs/manifest-guide.md`。

## 字段速查

| 字段 | 关键点 |
| --- | --- |
| `version` | 必填；上游正式版本号；避免 `nightly`（Scoop 会跳过 hash 校验）；不能含空格/斜杠 |
| `description` | 必填非空一行；本仓库与 CI 都要求 |
| `homepage` | 必填官方 URI；`checkver: "github"` 时须为仓库 URL，或用 `checkver.github` 对象 |
| `license` | 必填；SPDX 字符串，或 `{ "identifier": "...", "url": "..." }`；未知用 `Unknown` + URL |
| `##` | 注释字符串/数组；取代废弃的 `_comment` |
| `architecture` | `64bit` / `32bit` / `arm64`；每架构可放 `url`、`hash`、`extract_dir`、`bin`、`shortcuts`、`env_add_path`、`env_set`、脚本、installer/uninstaller；不要把 `extract_to` 放进来（schema 不允许） |
| `url` / `hash` | 顶层或架构内；URL 与 hash 数量一一对应；默认 SHA256 小写 hex；`#/name` 重命名下载文件 |
| `extract_dir` | 去掉归档单层顶层目录；先 `probe url` 确认 |
| `extract_to` | 解压到 app 目录下子目录；仅顶层（schema 限制） |
| `bin` | 相对安装目录；别名项 `[["prog.exe","alias","--arg"]]` 必须保留外层数组 |
| `shortcuts` | 始终数组的数组：`[target, label, args?, icon?]`；仅 GUI 需要 |
| `env_add_path` / `env_set` | 尽量少用；路径须在安装目录内；`env_set` 值支持如 `$dir` 展开 |
| `depends` / `suggest` | 运行时依赖自动安装；`suggest` 只是功能建议；不要构造版本约束链 |
| `persist` | 字符串/数组/`[source, target]` 重命名；卸载默认保留，`-p` 清除；文件类型需在 `pre_install` 创建 |
| `pre_install` / `post_install` / `pre_uninstall` / `post_uninstall` | PowerShell 字符串或数组；保持最小必要；`$dir` 在 `post_install` 指向 `current`，其他 hook/installer/uninstaller 多指向版本目录；`$persist_dir` 可用 |
| `installer` / `uninstaller` | `file`/`args`/`script`/`keep`；`uninstaller` 必须有 `file` 或 `script`；`keep` 是布尔值；文件须在 app 目录内 |
| `innosetup` | InnoSetup 安装器布尔标记；实际效果以 Windows 测试为准 |
| `psmodule` | `{ "name": "ModuleName" }`，与解压目录中的 `.psd1` 名称匹配 |
| `checkver` / `autoupdate` | 默认成对提供；`autoupdate` 可更新 url/hash/extract_dir/bin/shortcuts 等；`$version` 等变量见 `docs/autoupdate.md` |
| `notes` | 安装后提示，简短必要 |
| `msi` / `_comment` / `cookie` | 不要使用：废弃/已移除/未文档化 |

## 标准字段顺序

`##`, `$schema`, `version`, `description`, `homepage`, `license`, `notes`, `depends`, `suggest`, `architecture`, `url`, `hash`, `extract_dir`, `extract_to`, `pre_install`, `installer`, `innosetup`, `post_install`, `env_add_path`, `env_set`, `bin`, `shortcuts`, `psmodule`, `persist`, `pre_uninstall`, `uninstaller`, `post_uninstall`, `checkver`, `autoupdate`。

## 配方 1：便携 zip（单根目录 + CLI）

```json
{
    "version": "1.0.0",
    "description": "Portable example CLI",
    "homepage": "https://example.com/tool",
    "license": "MIT",
    "architecture": {
        "64bit": {
            "url": "https://example.com/tool-1.0.0-x64.zip",
            "hash": "<sha256>"
        }
    },
    "extract_dir": "tool-1.0.0-x64",
    "bin": "tool.exe",
    "checkver": {
        "github": "https://github.com/example/tool"
    },
    "autoupdate": {
        "architecture": {
            "64bit": {
                "url": "https://example.com/tool-$version-x64.zip",
                "hash": {
                    "url": "$baseurl/SHA256SUMS.txt"
                }
            }
        },
        "extract_dir": "tool-$version-x64"
    }
}
```

要点：版本化目录放 `autoupdate.extract_dir`；hash 优先从上游校验文件提取。

## 配方 2：GitHub Release 单文件 + 页面校验和

```json
{
    "version": "2.0.0",
    "description": "Single executable example",
    "homepage": "https://github.com/example/single",
    "license": "MIT",
    "architecture": {
        "64bit": {
            "url": "https://github.com/example/single/releases/download/v2.0.0/single.exe",
            "hash": "<sha256>"
        }
    },
    "bin": "single.exe",
    "checkver": "github",
    "autoupdate": {
        "architecture": {
            "64bit": {
                "url": "https://github.com/example/single/releases/download/v$version/single.exe"
            }
        }
    }
}
```

本次 `hash` 通过 `probe url` 或 API digest 获取；`autoupdate` 可自动走 GitHub API digest 模式。若上游发布 checksum 资产，优先写：

```json
"hash": {
    "url": "$baseurl/SHA256SUMS.txt"
}
```

若只能从 release 正文匹配：

```json
"hash": {
    "url": "https://github.com/example/single/releases/tag/v$version",
    "regex": "(?m)^\\s*([a-fA-F0-9]{64})\\s+single\\.exe$"
}
```

## 配方 3：多架构

- 每个架构独立 `architecture.<arch>.url` 和 `hash`；`autoupdate.architecture` 同步。
- 只有真实提供 arm64 资产时才写 `arm64`；不要用 x64 资产填 `arm64`。Windows 11 会在无 arm64 时自动回退到 64bit，Windows 10 回退到 32bit。
- 只有 32 位下载时才省略 `architecture`，顶层直接写 `url`/`hash`。

## 配方 4：持久化数据

目录（已存在于归档或由程序创建）：

```json
"persist": "data"
```

单个配置文件（归档中没有默认文件）：

```json
"pre_install": "if (!(Test-Path \"$dir\\config.json\")) { Set-Content -Path \"$dir\\config.json\" -Value '{}' -Encoding UTF8 }",
"persist": "config.json"
```

单个文件已由归档解压出来，直接 `"persist": "config.json"` 即可。若源和目标都不存在且未在 `pre_install` 创建，Scoop 会创建目录而不是文件。

重命名：

```json
"persist": [
    [
        "config",
        "user-config"
    ]
]
```

## 配方 5：安装器（最后选择）

```json
{
    "installer": {
        "file": "setup.exe",
        "args": [
            "/S",
            "/D=$dir"
        ],
        "keep": false
    },
    "uninstaller": {
        "script": "if (Test-Path \"$dir\\uninstall.exe\") { Start-Process \"$dir\\uninstall.exe\" -ArgumentList '/S' -Wait }"
    }
}
```

仅在安装器无法静态解包时使用；参数必须是官方支持的静默参数，安装目标必须是 `$dir`，且完整测试无 UAC/无系统级残留/卸载干净。`uninstaller` 若用 `file`，需提供 `args` 或 `script` 能正确卸载。

## 配方 6：MSI 提取

```json
{
    "version": "1.0.0",
    "description": "MSI extracted without installation",
    "homepage": "https://example.com/app",
    "license": "Proprietary",
    "url": "https://example.com/app-1.0.0.msi",
    "hash": "<sha256>",
    "bin": "app.exe"
}
```

不要写 `"msi"` 字段；用 `probe url` / 7-Zip 查看 MSI 内真实路径后设置 `bin`/`shortcuts`。需要 COM/注册表注册而无法纯提取时，才考虑安装器脚本并完整验证。

## 自动更新常见模板

- GitHub Release URL：
  ```json
  "checkver": "github",
  "autoupdate": {
      "url": "https://github.com/owner/repo/releases/download/v$version/app-$version.exe"
  }
  ```
  （若只有架构 URL，把 `url` 放 `autoupdate.architecture.<arch>`。）
- 页面正则 + 自定义版本重组：
  ```json
  "checkver": {
      "url": "https://example.com/download",
      "regex": "version-(?<version>\\d+(?:\\.\\d+)+)-win64\\.zip"
  },
  "autoupdate": {
      "url": "https://example.com/version-$matchVersion-win64.zip"
  }
  ```
- JSON 接口：
  ```json
  "checkver": {
      "url": "https://example.com/api/latest.json",
      "jsonpath": "$.version"
  },
  "autoupdate": {
      "url": "https://example.com/download/app-$version.zip"
  }
  ```

变量、hash 提取模式和参数细节见 `docs/autoupdate.md`。

## 反模式

- ❌ 猜测版本或哈希；把 `hash` 留空并声称完成。
- ❌ 把未经检查的安装器 URL 加 `#/dl.7z` 后假设可以解压。
- ❌ 未验证就使用 `installer.args` 静默参数，导致弹 UAC 或装到 `Program Files`。
- ❌ 用 `msi` / `_comment` / 未文档化字段。
- ❌ 在 `architecture` 下写 `extract_to`（schema 拒绝）。
- ❌ 把多个 URL 的 hash 写成一个字符串，或只给部分架构写 hash。
- ❌ 用 `latest` 下载地址或分支归档作为常规 release URL。
- ❌ 在 `pre_install`/`post_install` 中执行下载、提权、修改安全设置或写入用户凭据。
- ❌ 为通过校验而放宽测试/校验器；应修复 manifest 或报告阻塞。
- ❌ 只改版本号、不验证 URL/hash/目录结构、不运行 Windows 安装测试。
- ❌ 把单元素字符串数组留在 manifest（`STYLE002`），或使用 tab/LF/BOM。
- ❌ 为了测试把 `scoop config` 的全局设置随意改掉且不恢复；测试结束还原临时设置。
