# Manifest 字段参考与常见配方

本文以当前官方 `schema.json` 和 Scoop 源码行为为准，整理编写 `bucket/<app>.json` 时需要的字段、行为差异和常见配方。排版与提交规范见 [conventions.md](conventions.md)，自动更新细节见 [autoupdate.md](autoupdate.md)。

## 1. 一个最小可用示例

```json
{
    "version": "1.2.3",
    "description": "Example command line tool",
    "homepage": "https://github.com/example/tool",
    "license": "MIT",
    "architecture": {
        "64bit": {
            "url": "https://github.com/example/tool/releases/download/v1.2.3/tool-1.2.3-x64.zip",
            "hash": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
        }
    },
    "extract_dir": "tool-1.2.3",
    "bin": "tool.exe",
    "checkver": "github",
    "autoupdate": {
        "architecture": {
            "64bit": {
                "url": "https://github.com/example/tool/releases/download/v$version/tool-$version-x64.zip"
            }
        }
    }
}
```

- 顶层字段顺序、4 空格缩进、CRLF、数组写法见 [conventions.md](conventions.md)。
- 默认 hash 是 **小写 SHA256 十六进制**。可用 `sha512:`、`sha1:`、`md5:` 前缀指定其他算法，但新包应优先使用 SHA256。
- `autoupdate` 中未配置 hash 来源时，Scoop 会退回到下载新文件并本地计算 hash；能从上游客服端校验文件/API 提取时优先显式提取。

## 2. 基本元数据

### `version`

- 必填，字符串；schema 约束为 `^[\w.\-+_]+$`（字母、数字、点、下划线、加号、连字符），不能包含 `/`、空格或中文。实际安装时 Scoop 还会检查版本字符合法性。
- 应使用上游正式版本号；`nightly` 是特殊值：Scoop 会把它改写为 `nightly-YYYYMMDD` 并跳过 hash 校验，常规包不要用它规避校验。
- 文件名（`<app>.json` 的 `<app>`）是安装名，不要随意改名，否则会被视为新包。

### `description`

- 官方 Wiki 说“不是技术必需”，但现代 `ScoopInstaller/GithubActions` 校验和本仓库规范都要求非空的一行描述，schema 校验器也会检查 `META001`。
- 一句话说明软件是什么，中英文均可；按官方建议，若程序名与文件名相同，描述不必重复名称。

### `homepage`

- 必填，URI 字符串。写官方项目主页或官方仓库地址，不用第三方下载站。
- `checkver: "github"` 且使用字符串简写时，`homepage` 必须是该 GitHub 仓库 URL；主页和仓库不同时，改用 `checkver: { "github": "https://github.com/owner/repo" }`。

### `license`

- 必填；`ScoopInstaller/GithubActions` 和本仓库均要求 license。
- 已知开源许可证用 [SPDX identifier](https://spdx.org/licenses/)，例如 `MIT`、`GPL-3.0-only`、`Apache-2.0`、`Unlicense`。
- 非 SPDX 可选择 `Freeware`、`Proprietary`、`Public Domain`、`Shareware`、`Unknown`；建议写成对象并提供许可证链接：

  ```json
  "license": {
      "identifier": "Unknown",
      "url": "https://example.com/license"
  }
  ```

- 一个应用包含多个不同许可证时用逗号分隔；双许可证可选时用 `|` 分隔（如 `MIT|Apache-2.0`）。无法确认时不要猜测 SPDX，使用 `Unknown` 并附上游许可证页面。

### `##` 与 `_comment`

- `##` 是当前支持的注释字段，可写一行字符串或字符串数组，适合记录非标准打包原因、自动更新例外等。
- `_comment` 已废弃，新 manifest 不要使用（校验器会给 `STYLE003` warning）。

### `notes`

- 可选，字符串或数组；安装结束（以及显示安装信息）时展示给用户，可包含 `$dir`、`$original_dir`、`$persist_dir` 替换。
- 只放必要的首次配置提示，不要把关键安全信息只写在 notes 里。

## 3. 下载地址、哈希与架构

### `url`

- 字符串或字符串数组；schema 支持 HTTP、HTTPS、FTP；必须避免依赖目录页或 `/latest/` 这类会漂移的地址，优先使用版本化直接下载 URL。
- 多 URL 时与 `hash` 数组按顺序一一对应。
- URL 片段 `#/filename` 可以把下载文件重命名保存，片段必须以 `#/` 开头：

  ```json
  "url": "https://example.com/download/setup.exe#/dl.7z"
  ```

  Scoop 下载 `setup.exe`，保存为 `dl.7z`，然后按 7z 压缩包自动解压。常见于可被 7-Zip 打开的安装器；**使用前必须确认文件确实能被 7-Zip 正确解包**，不能只改后缀当解压魔法。
- URL 中不要直接写用户信息或 token。

### `hash`

- 字符串或与 `url` 数量一致的数组；默认 SHA256（64 位十六进制），也支持 `sha512:`、`sha1:`、`md5:` 前缀。
- 哈希数量与 URL 数量不一致会导致校验/安装失败（校验器报 `HASH002`）；完全缺失哈希会得到 `HASH001` warning，`--strict` 下失败，本仓库新包不允许缺失（除明确文档化的特殊版本如 nightly）。
- 哈希必须来自上游校验文件、GitHub Release digest 或自己下载的文件；不要从第三方页面抄未知哈希。`checkhashes.ps1 -Update` 只能用于“确认下载到的就是正确新版本”之后更新 manifest，不能用来掩盖上游资产被替换。
- 建议统一小写十六进制；Scoop 会自行归一化，但统一风格便于 diff。

### `architecture`

- 支持 `64bit`、`32bit`、`arm64` 三个子对象。子对象可包含（以当前 schema 为准）：
  - `url`、`hash`
  - `extract_dir`
  - `bin`、`shortcuts`
  - `env_add_path`、`env_set`
  - `pre_install`、`post_install`、`pre_uninstall`、`post_uninstall`
  - `installer`、`uninstaller`
  - `checkver`（少见，通常不放在这里）
- **注意**：`extract_to` 在源码里支持按架构读取，但当前 schema 的 `architecture` 子对象并没有 `extract_to`，放进 architecture 会被 schema 拒绝；放在顶层。
- 架构选择与回退行为（当前 `lib/manifest.ps1` / `lib/install.ps1`）：
  - 读取某属性时先找 `architecture.<当前架构>.<属性>`，不存在则回退到顶层同名属性（`arch_specific`）。
  - 当前机器没有显式 arm64 下载时：Windows 11（build >= 22000）回退到 `64bit`（x64 仿真），Windows 10 回退到 `32bit`。因此 arm64 manifest 应只声明确实支持的架构，避免把不兼容的包误装。
  - 找不到当前架构可用的 `url` 会报 “doesn't support current architecture”。
- 官方投稿规范：如果只有 32 位下载，不需要 `architecture`；其余情况（64 位、多架构）应使用 `architecture`。公共属性可放顶层供各架构回退，但 URL/hash 按架构写清楚。

## 4. 解压与安装目录

### `extract_dir`

- 压缩包内要提取的目录。最常见用途是去掉压缩包自带的单层顶层目录，例如压缩包内是 `tool-1.2.3/tool.exe`，设置 `"extract_dir": "tool-1.2.3"` 后安装目录根部直接是 `tool.exe`。
- 可以先运行 `probe url` 查看顶层目录与可执行文件，脚本会给出 `suggested_extract_dir`。
- 支持字符串或数组；路径应位于压缩包内部，不要尝试跳出安装目录。
- 解压后执行 `pre_install` 时 `$dir` 是当前版本目录（尚未切换到 `current`）。

### `extract_to`

- 将压缩包内容全部解压到安装目录下的指定子目录（字符串或数组）。当多个下载文件需要保留各自目录结构时使用。

### 支持的格式

应按 Scoop 当前解压实现和实际环境确认；常见 `.zip`、`.7z`、`.tar`、`.gz`、`.lzma`、`.lzh` 等归档可用，安装器类 `.exe`/`.msi` 也可在某些条件下被 7-Zip 等工具解包。不要把“扩展名支持”当成“内容一定能解包”，必须实际测试。

## 5. 可执行入口、快捷方式与环境变量

### `bin`

- 字符串或数组，路径相对安装目录；Scoop 会在 `...\shims` 生成 shim 并加入 PATH。
- 数组元素也可以是带别名和固定参数的数组：

  ```json
  "bin": [
      "tool.exe",
      [
          "tool.exe",
          "tool-alt",
          "--mode=alt"
      ]
  ]
  ```

- 只有一个别名 shim 时也必须保留外层数组：`"bin": [["program.exe", "alias"]]`；否则会被当成多个独立 shim。
- 入口可以是 `.exe`、`.cmd`、`.bat` 或 `.ps1` 脚本；目标不存在会导致安装中止。
- 纯 GUI 且不接受命令行参数的程序不需要放 `bin`；有 CLI 子命令的程序应提供 `bin`。

### `shortcuts`

- 字符串数组的数组，每项 `[目标相对路径, 快捷方式名称, 启动参数?, 图标相对路径?]`。例如：

  ```json
  "shortcuts": [
      [
          "tool-gui.exe",
          "Tool GUI"
      ]
  ]
  ```

- 名称支持子目录，例如 `"Sysinternals\\Process Explorer"`。目标、图标文件均相对安装目录。纯 CLI 工具不需要快捷键。

### `env_add_path`

- 字符串或数组，把安装目录下的子目录加入当前用户 PATH（`--global` 时加入系统 PATH）；目录必须在安装目录内部。适合程序需要从自身目录加载 DLL/资源，或目录中有大量工具不适合逐个建 shim 的情况。
- PATH 优先级和卸载清理较复杂，能用 `bin` 别名解决时优先用 `bin`。

### `env_set`

- 对象，设置环境变量；卸载时移除。值在安装时展开变量，例如：

  ```json
  "env_set": {
      "TOOL_HOME": "$dir",
      "TOOL_DATA": "$persist_dir"
  }
  ```

- 不要把用户已有变量无条件覆盖为会破坏其他软件的值；跨版本可变数据优先放 `persist` 而不是写死在 `env_set`。

## 6. 依赖与建议

### `depends`

- 字符串或数组，声明**运行时依赖**的 app 名；安装时若缺失会自动安装，默认取依赖的最新稳定版（可用 `python27` 这类专门 manifest 固定大版本）。
- Scoop 假定每个 app 尽量自包含，不是 NuGet/Bundler 式的库版本解算器；不要把共享库依赖做成复杂依赖链。
- 只有运行时缺少会报错/警告的依赖才放 `depends`；安装工具类依赖通常由文件扩展名自动识别（例如 7z、innounp 等）。`scoop status` 只对缺失的运行时依赖给警告，更新时若依赖已存在但版本较旧不会自动升级。

### `suggest`

- 可选功能建议映射，键是功能名，值是候选 app 数组：

  ```json
  "suggest": {
      "JDK": [
          "java/openjdk",
          "java/oraclejdk"
      ]
  }
  ```

- 某个候选项已安装时，该功能视为已满足，不再提示。跨 bucket 可用 `bucket/app` 形式明确来源。

## 7. 持久化数据：`persist`

- 用于让配置、数据库、缓存等跨升级保留。默认存放在 `~/scoop/persist/<app>`（`--global` 时为 `%ProgramData%\scoop\persist\<app>`），安装时可通过 `$persist_dir` 访问。
- 写法：字符串、数组；数组项可以是原路径，也可以是 `[安装目录内原路径, persist 目录内目标名]`：

  ```json
  "persist": [
      "config",
      [
          "data",
          "user-data"
      ]
  ]
  ```

- Scoop 用目录 junction 或文件硬链接把安装目录中的路径链接到持久化目录。
- **重要细节**：如果持久化目标已存在，安装时会把新解压出的同名源路径重命名为 `<source>.original`，再建立链接；如果源和目标都不存在，Scoop 默认创建一个**空目录**。因此要持久化一个配置文件（文件而非目录）时，应在 `pre_install` 中确保该文件已存在于 `$dir`，不要等到 `post_install`——持久化处理发生在 `post_install` 之前。
- 卸载默认保留 persist 数据；用户可用 `scoop uninstall -p <app>` 连带清除。manifest 不应假设卸载会删除用户配置。

## 8. 安装前后脚本与安装器

### `pre_install` / `post_install` / `pre_uninstall` / `post_uninstall`

- 字符串或字符串数组，内容是 PowerShell 命令，由 Scoop 以 `[scriptblock]::Create(...)` 执行。保持简短、幂等、可审计；任意代码都会以当前用户权限运行。
- 可用变量（官方 Wiki 与 `lib/install.ps1`）：

  | 变量 | 含义 |
  | --- | --- |
  | `$app` | app 名（manifest 文件名） |
  | `$architecture` | 当前安装架构：`64bit` / `32bit` / `arm64` |
  | `$cmd` | 当前命令：`install` / `update` / `uninstall` |
  | `$global` | 是否为全局安装，`$true` / `$false` |
  | `$manifest` | 反序列化后的 manifest 对象 |
  | `$version` | 正在安装/卸载的版本 |
  | `$dir` | 安装目录；`pre_install`、`pre_uninstall`、`post_uninstall`、installer/uninstaller script 中是带版本号的真实目录，`post_install` 中指向 `current` |
  | `$original_dir` | 带版本号的真实安装目录 |
  | `$persist_dir` | 当前 app 的持久化目录 |
  | `$bucketsdir` / `$cachedir` / `$cfgpath` / `$globaldir` / `$modulesdir` / `$scoopdir` / `$oldscoopdir` | 对应 Scoop 路径 |
  | `$cfg` | Scoop 配置对象 |

- 可用 `appdir <otherapp>` 获取另一个已安装 app 的目录，例如检查是否安装了其他程序。
- 执行顺序：下载 → 解压 → `pre_install` → installer → 创建 `current` junction → shims/快捷方式/psmodule/env → persist → `post_install`。卸载时对应执行 `pre_uninstall`、uninstaller、移除文件、`post_uninstall`。
- 常见用途：创建默认配置文件（随后由 `persist` 持久化）、清理下载包中不需要的文件、写便携配置。尽量少改注册表、系统 PATH 或安装目录之外的内容。
- 该 app 专属的辅助脚本和 `.reg` 放 `scripts/<app>/`，不要直接塞进顶层 `scripts/`。

### `installer` 与 `uninstaller`

- 用于非 MSI 安装器；格式：

  ```json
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
  ```

- `file`：安装器可执行文件相对安装目录的路径；`uninstaller` 必须显式给出 `file` 或 `script`（schema 的 `oneOf`）。文件必须位于 app 目录内，且未找到会中止安装。
- `args`：字符串或数组，支持变量替换；`keep: true`（布尔值）表示安装后保留下载的安装器（例如卸载时还要用）。`uninstaller` 会忽略 `keep`。
- `script`：PowerShell 命令字符串或数组；只写 `script` 时不会自动运行 `file`。当同时存在 `file`/`args` 时，Scoop 运行文件后会继续执行 `script`。
- 可用变量与 pre/post 脚本相同，包括 `$fname`（最后下载的文件）、`$manifest`、`$architecture`、`$dir` 等。
- **优先便携解压**：如果安装器只是把文件写到 app 目录，优先调查 7-Zip 可解包并用 `#/dl.7z`，避免静默安装参数/UAC/全局副作用。必须运行安装器时，选择官方静默参数和安装到 `$dir` 的选项，避免安装到 `Program Files` 或写入系统级内容。
- `innosetup: true`：布尔值，用于标记 InnoSetup 安装器（当前 schema 支持）。是否可用它自动处理应由实际安装测试确认。
- **MSI**：不要使用已废弃且被当前 schema 拒绝的 `msi` 字段。官方做法是不写 `msi` 属性，像处理压缩包一样提取 `.msi` 内容（不运行完整安装）。若 MSI 必须走安装流程，使用 `installer`/`uninstaller` 脚本并确保不需要管理员权限，且完整测试卸载。

### `psmodule`

- 将包作为 PowerShell 模块安装到 `~/scoop/modules` 并自动加入模块路径：

  ```json
  "psmodule": {
      "name": "MyModule"
  }
  ```

- `name` 必需，且应与解压目录中的模块清单（`.psd1`）名称匹配，否则 PowerShell 无法识别模块。

## 9. 已废弃或不应使用的内容

- `_comment`：用 `##` 代替。
- `msi`：已废弃，当前 schema 不允许；改为提取 `.msi` 或 `installer` 脚本。
- `cookie`：schema 中存在但属于未文档化字段，除非有明确上游场景，不要使用。
- 不要写 schema 未定义的字段（`SCHEMA001` 会报 `additional property ... is not allowed`），常见原因是把架构子字段放到顶层或拼写错误。

## 10. 常见包型配方

### 10.1 便携 zip（单层顶层目录）

```json
{
    "version": "1.0.0",
    "description": "Portable example tool",
    "homepage": "https://example.com/tool",
    "license": "MIT",
    "architecture": {
        "64bit": {
            "url": "https://example.com/tool-1.0.0-win64.zip",
            "hash": "<sha256>"
        }
    },
    "extract_dir": "tool-1.0.0-win64",
    "bin": "tool.exe",
    "checkver": "github",
    "autoupdate": {
        "url": "https://example.com/tool-$version-win64.zip",
        "extract_dir": "tool-$version-win64"
    }
}
```

如果压缩包内还有版本号目录，记得让 `autoupdate.extract_dir` 同步使用 `$version`。

### 10.2 单 exe GitHub Release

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
                "url": "https://github.com/example/single/releases/download/v$version/single.exe",
                "hash": {
                    "url": "https://github.com/example/single/releases/tag/v$version",
                    "regex": "(?m)^\\s*([a-fA-F0-9]{64})\\s+single\\.exe$"
                }
            }
        }
    }
}
```

若 release 页面没有校验和，可省略 `hash` 块让 Scoop 下载后本地计算 SHA256；若上游提供 `SHA256SUMS` 文件，优先使用：

```json
"hash": {
    "url": "$baseurl/SHA256SUMS.txt"
}
```

### 10.3 多架构

```json
"architecture": {
    "64bit": {
        "url": "https://example.com/tool-$version-x64.zip",
        "hash": "<x64-sha256>",
        "extract_dir": "tool-x64"
    },
    "32bit": {
        "url": "https://example.com/tool-$version-x86.zip",
        "hash": "<x86-sha256>",
        "extract_dir": "tool-x86"
    },
    "arm64": {
        "url": "https://example.com/tool-$version-arm64.zip",
        "hash": "<arm64-sha256>",
        "extract_dir": "tool-arm64"
    }
}
```

示例为说明结构省略了外层 JSON；实际每个版本 URL/hash 必须对应真实资产，`autoupdate.architecture` 中同步维护。

### 10.4 持久化配置文件（文件类型）

```json
{
    "pre_install": "if (!(Test-Path \"$dir\\config.json\")) { Set-Content -Path \"$dir\\config.json\" -Value '{}' -Encoding UTF8 }",
    "persist": "config.json"
}
```

先由 `pre_install` 在 `$dir` 中创建文件，随后 persist 才能以硬链接方式正确持久化文件；如果直接 persist 一个解压包里不存在的文件，Scoop 默认会创建目录。

### 10.5 安装器

```json
{
    "installer": {
        "file": "setup.exe",
        "args": [
            "/S",
            "/D=$dir"
        ]
    },
    "uninstaller": {
        "script": "Start-Process \"$dir\\uninstall.exe\" -ArgumentList '/S' -Wait"
    }
}
```

优先检查是否可用 `#/dl.7z` 直接解包；安装器方案必须验证静默参数确实有效、不需要 UAC、卸载后文件/快捷方式/环境变量清理干净。

### 10.6 MSI 提取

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

不要添加 `msi` 字段；安装后用 `probe url` 或 7-Zip 查看 MSI 内实际文件路径以确定 `bin`/`shortcuts`。如有安装器特有的注册表/COM 需求，需要改用 `installer` 方案并完整测试。
