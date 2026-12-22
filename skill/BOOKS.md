# 100 本书系列制作规范（基于 `skill/SKILL.md` 的读书闲聊语境适配）

本系列将 Notion `100 books`（《开智与健全人格：AI时代的100本书》）中的每一本书做成一人讲、一人听的双人播客，发布到当前《我的无限电台》仓库，进度记录在 `state/books-index.json`。

## 选题轮转规则

- 按七大模块循环轮转（模块一 → 模块七 → 回到模块一），每次取该模块内编号最小的未制作书目，更新 `state/books-index.json` 的 `rotation.last_module_index`。

## 写法

全部按 `skill/SKILL.md`，读书集另外注意：

- 一集讲两到四件事，不按目录过，不做全书导读。
- 主讲直接讲书里的内容，不讲“这本书说了什么”。书名、作者在开头说一次就够。
- 搭档没读过这本书。书里的反转对他也是反转。
- 事实只来自 Notion 书目笔记，或这次真的打开过并写进 `sources` 的资料。笔记里标了“有争议”“后来有修正”的地方，照实说。
- 笔记里的书评式内容（适合谁读、哪几章好读、和书单的关系）不进稿子。

## 本地配音命令（Apple 芯片 MLX）

```bash
/Users/bm/Models/qwen-tts/.venv/bin/python tools/local_publish.py --engine mlx --only <id>
```
