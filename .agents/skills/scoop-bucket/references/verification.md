# 校验与验收

## 1. 静态校验

```powershell
# 全量审计（error 使退出码为 1；warning 仅报告）
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate

# 新增/更新包严格验收：0 error + 0 warning
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate --strict bucket/<app>.json

# 供程序读取
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py validate --json
```

校验项：JSON 重复键/语法、官方固定版 schema、UTF-8 无 BOM、CRLF、末尾换行、行尾空格、tab 缩进、4 空格标准排版、`description`、字段顺序、单元素数组、`_comment`、URL/hash 数量、checkver/autoupdate 是否存在。

规则编号与含义见 `docs/testing-and-troubleshooting.md`。如果脚本自身有改动，运行：

```powershell
python -m unittest discover -s .agents/skills/scoop-bucket/scripts/tests -p "test_*.py" -v
```

## 2. 上游事实核查

```powershell
# 最新正式 release、许可证、各资产 URL/size/GitHub API sha256 digest
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe github owner/repo

# 指定 tag
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe github owner/repo --tag v1.2.3

# 实际下载到临时目录验证可达性、SHA256、归档顶层目录与候选入口
python .agents/skills/scoop-bucket/scripts/scoop_manifest.py probe url "https://.../asset.zip"
```

- 设置 `GITHUB_TOKEN` 可提高 GitHub API 限额；不要把 token 写入 manifest 或输出。
- `probe url` 永不执行下载文件；7z/rar/msi 需要本机有 `7z`/`7zz`/`7za` 才能列出内容。
- 校验和必须独立核对：API digest、上游 checksum 文件/页面或实际下载计算三者能互相印证更佳。只有实际下载 hash 时，要明确这是自行计算值。

## 3. Windows 官方脚本

需要 Windows + Scoop 可用：

```powershell
.\bin\formatjson.ps1 <app>
.\bin\checkurls.ps1 <app>
.\bin\checkhashes.ps1 <app>
.\bin\checkver.ps1 <app>
```

自动更新验证：

```powershell
# 仅检查
.\bin\checkver.ps1 <app>

# 更新并查看 diff
.\bin\checkver.ps1 <app> -Update
git diff bucket/<app>.json

# 强制按当前版本重算 URL/hash（不升版本也可验证模板）
.\bin\checkver.ps1 <app> -ForceUpdate

# 再次核对 hash
.\bin\checkhashes.ps1 <app>
```

若需确认“旧版本能升级到新版本”，可临时把 manifest 的 `version` 改为旧版本、运行 `-Update -ForceUpdate`，验证后确保最终 manifest 指向最新正式版本。`checkhashes.ps1 -Update` 会重写文件，只应在确认上游变更可信后使用。

## 4. Windows 端到端测试清单

- [ ] 安装成功：`scoop install <local manifest 或 bucket/app>`，无未预期 UAC/系统目录写入。
- [ ] `bin` 中每个命令可从新终端运行；别名/固定参数按预期工作。
- [ ] GUI 快捷方式存在、名称/目标正确；CLI 不需要快捷方式。
- [ ] `env_add_path`/`env_set` 生效并在卸载后清理（如果使用）。
- [ ] 便携数据/配置在升级或重装后保留；文件持久化未变成空目录。
- [ ] 自动更新产生的 URL/hash 可用（`checkver -u`、`checkver -f`）。
- [ ] 旧版本升级到新版本正常（如适用）。
- [ ] 卸载干净：`scoop uninstall <app>`；如果测试 `-p` 明确知道会删除 persist 数据。
- [ ] `scoop cleanup <app>` 无异常。
- [ ] 如果以普通用户安装失败，确认是否必须管理员；尽量修正 manifest 而不是要求提权。

## 5. 交付汇报模板

```text
已完成：
- 修改/新增 files...
- 上游依据：<release URL/tag，license 来源，hash 来源>
- 已运行：<validate --strict 结果、probe 结果、checkver/checkhashes/安装测试 等>

未验证 / 风险：
- 例如：当前为 Linux 环境，未执行 Windows 上的 scoop install/upgrade/uninstall
- 上游未提供校验和，autoupdate 将退回本地下载计算 hash
- 许可证为 Unknown（附 URL）
```

不要省略“未验证”部分；也不要把脚本运行成功写成“已完整测试”。

## 6. 常见失败速查

| 失败/提示 | 处理 |
| --- | --- |
| `validate` 报 `SCHEMA001 additional property` | 查字段拼写、是否把架构专属字段放错层级、是否用了 `msi` |
| `HASH002` | 对齐每个 `url` 数组与对应 `hash` 数组的顺序和数量 |
| `HASH001`/`AUTO001` | 新包补 hash、`checkver`、`autoupdate`；确无版本源则在 `##` 说明并接受 warning（新包严格验收下需用户批准例外） |
| `STYLE001`/`STYLE002` | 按推荐字段顺序重排；单元素数组改字符串（保留结构化例外） |
| `FMT001`/`FMT002`/`FMT004` | 统一 CRLF、去掉 BOM、清行尾空白；用 EditorConfig 兼容编辑器 |
| `FMT005` | 用 4 空格标准 JSON 重写或 Windows `bin/formatjson.ps1 <app>` |
| `checkver` 无匹配 | 检查 GitHub 是否为正式 release、页面/regex、tag 前缀；打开 `scoop config debug $true` |
| hash 提取失败 | 检查 `hash.url` 拼接、文件名、正则；GitHub Release 用内置 API digest；最后允许本地下载回退 |
| 解压路径错 | `probe url` 查顶层目录，修正 `extract_dir` / `autoupdate.extract_dir` |
| shim 不存在 | 检查 `bin` 相对路径是否真实存在，`extract_dir` 是否展开正确 |
| persist 变目录 | 在 `pre_install` 创建文件；确认 persist 处理发生在 `post_install` 之前 |
| 安装器弹 UAC/装到系统目录 | 改为便携解包；否则检查官方静默参数与安装目录参数，测试普通用户安装 |
| 更新/卸载失败提示进程运行中 | 关闭程序后重试 |
| Pester/`bin/test.ps1` 环境失败 | 当前仓库为旧模板，检查 Pester/BuildHelpers 依赖；静态校验通过不能替代真实安装测试 |
