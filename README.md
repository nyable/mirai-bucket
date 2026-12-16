# mirai-bucket

个人维护的 [Scoop](https://scoop.sh) 自定义 bucket，主要收录常用开发、效率和中文本地化工具。

## 添加 bucket

```powershell
scoop bucket add mirai https://github.com/nyable/mirai-bucket
```

安装包时使用 `<bucket>/<app>`，例如：

```powershell
scoop search asoul
scoop install mirai/asoul
```

## 仓库结构

```text
bucket/                       当前可安装的 manifest（<app>.json）
deprecated/                   已下架 manifest，仅作历史保留
scripts/                      应用辅助文件（如 scripts/<app>/ 下的 .reg/.ps1），不是 bucket 工具目录
bin/                          委托给 Scoop 官方工具的 PowerShell 包装脚本
docs/                         自定义 bucket 文档
.agents/skills/scoop-bucket/  新增/维护软件包用的项目级 Agent Skill 与校验、探查脚本
.github/                      CI、Excavator 与 issue/PR 自动处理工作流
```

## 文档

文档从 Scoop 官方 Wiki、当前 `schema.json`、官方模板、测试与 Scoop 源码整理而来，并补充本仓库约定。完整索引见 [`docs/README.md`](docs/README.md)。

- [Bucket 基础与本地工作流](docs/bucket-basics.md)
- [Manifest 字段参考与常见配方](docs/manifest-guide.md)
- [checkver / autoupdate 与 hash 提取](docs/autoupdate.md)
- [本仓库规范与安全约束](docs/conventions.md)
- [测试、校验与故障排查](docs/testing-and-troubleshooting.md)
- [官方资料与差异说明](docs/references.md)

## 给 Agent 使用的 Skill

仓库内置项目级 skill [`scoop-bucket`](.agents/skills/scoop-bucket/SKILL.md)，覆盖新增、更新、修复、废弃和审计软件包。OpenCode 等支持 Agent Skills 的工具会自动发现 `.agents/skills`；也可以直接指定加载：

```text
@scoop-bucket 帮我添加 xxx 到 bucket
```

Skill 自带离线校验与上游探查脚本（仅依赖 Python 3 标准库）：

```powershell
# 离线校验 manifest（默认检查 bucket/；--strict 把 warning 也视为失败）
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate --strict bucket/example.json

# 查看 GitHub 最新正式 release、资产、哈希与许可证
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe github owner/repo

# 下载到临时目录、计算 SHA256 并安全查看压缩包结构（不执行下载文件）
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe url https://example.com/app.zip

# 运行脚本自身的单元测试
python -m unittest discover -s .agents/skills/scoop-bucket/scripts/tests -p "test_*.py"
```

脚本只做静态校验与探查，**不能替代 Windows 上的真实 `scoop install` 测试**。完整验收流程见 [测试与故障排查](docs/testing-and-troubleshooting.md)。

## 参与维护

新增或修改 manifest 前，请先阅读 [规范与安全约束](docs/conventions.md)，并按 [manifest 指南](docs/manifest-guide.md) 的字段顺序和格式编写。Windows 上可用的官方包装脚本：

```powershell
.\bin\formatjson.ps1 <app>
.\bin\checkurls.ps1 <app>
.\bin\checkhashes.ps1 <app>
.\bin\checkver.ps1 <app>
.\bin\checkver.ps1 <app> -Update
```

## 许可证

本仓库内容遵循仓库根目录的 `LICENSE`（Unlicense）。第三方软件本身遵循其各自许可证，manifest 仅指向上游官方发布地址。
