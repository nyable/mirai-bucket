# 官方资料与差异说明

资料最后核对日期：**2026-12-16**。以当前 Scoop `master` 分支的 schema、测试和源码与 Wiki 对照整理。

## 1. 官方 Wiki

- Wiki 首页：<https://github.com/ScoopInstaller/Scoop/wiki>
- [Buckets](https://github.com/ScoopInstaller/Scoop/wiki/Buckets)：bucket 概念、添加与创建自定义 bucket、BucketTemplate、`scoop-bucket` topic
- [App Manifests](https://github.com/ScoopInstaller/Scoop/wiki/App-Manifests)：manifest 字段参考
- [Creating an app manifest](https://github.com/ScoopInstaller/Scoop/wiki/Creating-an-app-manifest)：最小示例与分享方式
- [App Manifest Autoupdate](https://github.com/ScoopInstaller/Scoop/wiki/App-Manifest-Autoupdate)：`checkver`、`autoupdate`、hash 提取、变量
- [Dependencies](https://github.com/ScoopInstaller/Scoop/wiki/Dependencies)：运行时依赖与安装时依赖、版本策略
- [Persistent data](https://github.com/ScoopInstaller/Scoop/wiki/Persistent-data)：`persist` 与 `$persist_dir`、卸载保留/清除
- [Pre and Post (un)install scripts](https://github.com/ScoopInstaller/Scoop/wiki/Pre-Post-\(un\)install-scripts)：脚本变量、`$dir` 差异、`appdir`
- [PowerShell Modules](https://github.com/ScoopInstaller/Scoop/wiki/PowerShell-Modules)：`psmodule`
- [The 'Current' Version Alias](https://github.com/ScoopInstaller/Scoop/wiki/The-'Current'-Version-Alias)：`current` junction 的作用
- [Scoop Folder Layout](https://github.com/ScoopInstaller/Scoop/wiki/Scoop-Folder-Layout)：Scoop 目录布局
- [Global Installs](https://github.com/ScoopInstaller/Scoop/wiki/Global-Installs)：`--global` 与管理员权限
- [Criteria for including apps in the main bucket](https://github.com/ScoopInstaller/Scoop/wiki/Criteria-for-including-apps-in-the-main-bucket)：主 bucket 收录标准（自定义 bucket 不需要满足同样门槛）
- [Open With and Icons](https://github.com/ScoopInstaller/Scoop/wiki/Open-With-Icons)：文件关联与 `scripts/<app>` 辅助脚本背景
- [Antivirus false positive](https://github.com/ScoopInstaller/Scoop/wiki/Antivirus-false-positive)：杀毒软件误报
- [FAQ](https://github.com/ScoopInstaller/Scoop/wiki/FAQ)

## 2. 官方仓库与规范

- [Scoop schema.json](https://github.com/ScoopInstaller/Scoop/blob/master/schema.json)：当前 manifest 的 JSON Schema，`docs` 与校验脚本的事实依据
- [Scoop lib/manifest.ps1](https://github.com/ScoopInstaller/Scoop/blob/master/lib/manifest.ps1)：`arch_specific`、架构支持选择、manifest 加载
- [Scoop lib/install.ps1](https://github.com/ScoopInstaller/Scoop/blob/master/lib/install.ps1)：安装顺序、shim、shortcut、env、persist、hook 脚本、persist 默认空目录行为
- [Scoop lib/autoupdate.ps1](https://github.com/ScoopInstaller/Scoop/blob/master/lib/autoupdate.ps1)：版本变量、URL 变量、hash 提取模式（含 `github`）、自动更新属性替换
- [Scoop 文件测试 Scoop-00File.Tests.ps1](https://github.com/ScoopInstaller/Scoop/blob/master/test/Scoop-00File.Tests.ps1)：CRLF、无 BOM、末尾换行、空白与 PowerShell 语法检查
- [Scoop schema 测试 Import-Bucket-Tests.ps1](https://github.com/ScoopInstaller/Scoop/blob/master/test/Import-Bucket-Tests.ps1)：Pester 5 / BuildHelpers 测试和 schema 校验
- [ScoopInstaller/BucketTemplate](https://github.com/ScoopInstaller/BucketTemplate)：官方 bucket 模板、工作流与 `bin/` 脚本
- [BucketTemplate manifest 模板](https://github.com/ScoopInstaller/BucketTemplate/blob/master/bucket/app-name.json.template)
- [ScoopInstaller/GithubActions](https://github.com/ScoopInstaller/GithubActions)：Excavator、PR/issue 校验器（JSON 格式、必需属性、哈希、checkver、autoupdate）
- [Scoop 官方 Contributing Guide](https://github.com/ScoopInstaller/.github/blob/main/.github/CONTRIBUTING.md)：字段顺序、license、SPDX、架构规范、PR 标题与自动更新要求
- [Scoop 官方仓库](https://github.com/ScoopInstaller/Scoop)

## 3. Wiki 与当前 schema / 源码的已知差异

编写文档时发现以下差异，已在相关文档中按当前实现处理：

1. **`description`**：Wiki 说“不技术必需”，但当前 `ScoopInstaller/GithubActions` 校验器要求 Description/License，本仓库也将其列为必填（`META001`）。
2. **`hash`**：schema 的 `required` 不包含 `hash`，但本仓库规范性要求与新包验收要求提供（缺失为 warning，strict 失败）。
3. **`msi`**：Wiki 标记为 deprecated，当前 `schema.json` 中已经没有 `msi` 属性，写入会被 schema 拒绝。按官方新方式将 `.msi` 作为可提取归档处理，或使用 `installer` 脚本。
4. **`autoupdate.hash.mode: github`**：当前 schema 和 `lib/autoupdate.ps1` 支持（GitHub Release 资产 digest 自动模式），Wiki 的 autoupdate 页面没有完整说明。
5. **变量差异**：当前 `lib/autoupdate.ps1` 还支持 `$dotVersion`、`$urlNoExt`、`$basenameNoExt` 等 Wiki 未列出的变量；本文档的变量表按当前源码列出。
6. **`architecture` 子字段**：源码 `arch_specific` 支持 `extract_to`，但当前 schema 的 architecture 子对象不包含 `extract_to`，因此文档建议放顶层。schema 也补充了 Wiki 未列的 `env_add_path`、`env_set`、`pre_uninstall`、`post_uninstall`、`checkver` 等架构字段。
7. **`_comment`**：当前 schema 仍允许但 deprecated，新包应使用 `##`。
8. **`ScoopInstaller/GithubActions` 行动**：README 展示的现代工作流使用固定版本的 `actions/checkout`、权限声明和 Pester 5 测试；本仓库工作流已按当前官方 `BucketTemplate` 对齐，并增加 Linux 离线校验任务（`auto-pr.ps1` 仍保留模板占位符，使用前需填写 upstream）。
9. **`persist` 空目标**：源码在源和目标都不存在时创建空目录，并将默认行为保留给目录持久化；文件持久化需在 `pre_install` 创建源文件，文档已补充该实践注意点。
10. **ARM64 回退**：无显式 arm64 资产时，Win11（build >= 22000）回退到 64bit，Win10 回退到 32bit；文档在 architecture 节记录了这一行为。

## 4. 本仓库固定 schema 的来源

- 文件：`.agents/skills/scoop-bucket/assets/schema.json`
- 来源：`https://raw.githubusercontent.com/ScoopInstaller/Scoop/master/schema.json`
- 获取日期：2026-12-16
- 上游原始内容（LF，尚未按仓库规范转为 CRLF）SHA256：`64ec829c70758d3fba2c8c168a5901a64408a6493efda25f172b0fe4505caac0`
- Scoop 许可证：Unlicense 或 MIT（任选其一）；schema 来自 Scoop 仓库。
- 更新方式：重新下载该 URL 覆盖文件，记录新的 SHA256，运行脚本单元测试与 `validate`；不要随意改动校验器来掩盖新 schema 报错。更新前先确认新 schema 对现有 manifest 的影响。
