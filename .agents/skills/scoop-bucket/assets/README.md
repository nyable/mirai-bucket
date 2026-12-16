# Skill 资源说明

- `schema.json`：固定版本的 Scoop 官方 manifest JSON Schema，供 `scoop_manifest.py validate` 离线校验使用。来源、核对日期、SHA256 与更新方法见仓库 `docs/references.md` 第 4 节。
- `manifest-template.json`：本仓库出发模板，包含 `##` 说明和推荐字段顺序；复制后必须删除未使用字段并替换占位符，不能直接提交模板本身。
- 所有文件遵守仓库文本格式：UTF-8 无 BOM、CRLF、末尾换行、无行尾空格。
