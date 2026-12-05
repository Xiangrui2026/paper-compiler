# Paper Compiler

将 Markdown 论文草稿整理为可编译的 LaTeX 工程，支持稿件元数据、题名引文、图注和三线表。流程见 [SKILL.md](SKILL.md)。

## 安装与依赖

将仓库放在 Codex 能发现的 Skills 目录下，目录名为 `paper-compiler`。

- **依赖 Skill** [latex-typesetting-system](https://github.com/Xiangrui2026/latex-typesetting-system)。完整工作流使用它创建独立任务目录、构建 LaTeX 与检查 PDF。只解析或规范化稿件时，可以直接运行本仓库的脚本。
- **本机软件** Python 3 和 Pandoc 3.x。`inspect` 与 `render --normalized-only` 只需要 Python。编译根据模板使用 XeLaTeX、BibTeX 或 Biber。
- **可选集成** Zotero MCP 用于核对题录，Better BibTeX 用于导出引文。Obsidian 插件 [zotero-paper-suggest](https://github.com/Xiangrui2026/zotero-paper-suggest) 可在编辑器中插入题名引文。需要 Word 交付时，可另用 [paper-tex-word](https://github.com/Xiangrui2026/paper-tex-word)。

## 使用

```sh
python scripts/compile_paper.py inspect DRAFT.md
python scripts/compile_paper.py render DRAFT.md --spec paper.json --output NEW_OUTPUT
```

稿件格式、`paper.json` 示例和引文规则见 [SKILL.md](SKILL.md)。使用自己的写作规范时，可在本机创建 `LOCAL.md`。该文件及本地稿件目录由 Git 忽略。内附 arXiv 排版样式的许可见 [许可证](assets/arxiv/LICENSE-arxiv-style.txt)。
