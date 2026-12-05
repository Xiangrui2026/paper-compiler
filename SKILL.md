---
name: paper-compiler
description: 按本库「论文排版-模板」把 Markdown 论文草稿转换为可复编译的 LaTeX 工程和 PDF，处理作者元数据、Zotero 题名引文、AI 批注、图注及三线表。用于 Markdown 论文编译、arXiv 风格排版和换用指定期刊模板。
---

# 论文编译器

以作者指定的草稿、版式和引文规则为准。如果本机 Skill 目录存在 `LOCAL.md`，可按当前任务授权读取其中的本地写作约定。遇到影响署名、文献身份或版式的歧义，在确定前先处理可独立完成的工作。

1. 在 latex-typesetting-system 下创建独立论文工作区。原始草稿和附件只读，保留输入副本、解析结果和编译日志。先运行 `scripts/compile_paper.py inspect DRAFT.md`，分别读取论文元数据、全稿排版约定和引文说明，再据此准备目标模板和编译配置。
2. 用独立的 `---` 结束稿首的 `## Metadata` 和可选的 `## Specification`，下一行起进入正文。正文从 `##` 起，与 LaTeX 的 `\section` 对应。`## 摘要` 或 `## Abstract` 映射至摘要环境。`## 引用文献说明`、行内 `\批注\` 和 `ai` 围栏块由编译器剔除。独立图片后紧邻的 `ai` 块以 `图注：` 或 `Caption:` 写需印出的图注。图注用纯文本，其他说明另起行。Markdown 管道表格交给 Pandoc 转换为 booktabs 三线表。
3. 按每个 `^{Zotero 中的文献题名}` 搜索 Zotero MCP（`search_library`，题名优先精确匹配），核对作者、日期、DOI 和版本。有重名时用引文说明和条目详情消歧。对选中的 item key 用 `export_bibliography` 导出模板所需格式，并记录实际 citekey。Better BibTeX 不可用时用 `get_item_details` 获取结构化元数据，据实生成对应的 BibTeX 条目并记录来源、版本和回退方式。已有可信 `.bib` 时可复用经核对的条目。个人通讯等非文献来源通过 `^{=}` 排为页脚脚注，详见下节。
4. `arxiv` 使用内附的社区 `arxiv.sty` 模板，默认用 XeLaTeX、natbib 和 BibTeX。本脚本生成 `main.tex`、已核对的 `.bib` 和本地图片。其他模板读取 latex-typesetting-system 的论文模块或用户提供的工程，沿用其类、元数据字段、文献驱动和样式。可用 `--normalized-only` 获取处理过的 Markdown 正文和附件，再接入对应工程。文献发现、学术内容修订、图件加工或 Word 交付在任务需要时调用相应技能。
5. 审阅 TeX 与图表附件后用 latex-typesetting-system 的 `workspace.py build --task TASK --source source/paper/main.tex --bibliography bibtex` 构建，按实际模板选择文献驱动。检查最终日志、PDF 逐页渲染、图注、公式、引文和文末书目，并核对私有文字没有进入 `.tex` 或 PDF。交付 Markdown、可复编译的 LaTeX 工程和 PDF，注明模板来源、需作者核对的内容以及尚未验证的环节。

## 稿首约定

- `## Metadata` 放本篇论文的题目、作者、单位等稿件信息。
- `## Specification` 紧接在 `## Metadata` 后、正文分隔线前。把全稿或多处重复使用的约定集中写在这里，例如模板、摘要及关键词的语言、双语图注规则、三线表要求和引文样式。具体图注文字仍写在对应图片的 `ai` 块，个别位置的排版要求也可以就地补充。

`inspect` 单独返回 `metadata` 和 `specification`。按 `Specification` 的自然语言说明选择模板、填写编译配置，必要时适配目标模板。两个章节的原文都留在草稿。`Specification` 可以为空，已有草稿可沿用只有 `Metadata` 的写法。

Obsidian 的「Zotero 论文补全」可插入 `^{文献题名}`。同名条目会写作 `^{文献题名|zotero:条目键}`，`inspect` 另外给出 `zotero_item_keys`。用该键获取并核对条目详情，配置 `citations` 时以 `inspect` 列出的完整标识为键。标题中的花括号或反斜杠由补全插件自动转义。

在 `## Specification` 下单独写一行 `Zotero 收藏夹：论文资料`，可将补全搜索限定到该收藏夹。同名收藏夹可写完整路径，例如 `Zotero 收藏夹：项目 / 论文资料`。空查询优先列本稿已引用的论文。补全菜单中的 `Tab` 在收藏夹和全库之间切换。

## 个人通讯和其他特殊引文

在引用位置写 `^{=}`。在稿末的 `## 引用文献说明` 中，按正文出现顺序用 `特殊引文 1：`、`特殊引文 2：` 等填写脚注。冒号后整行写要印出的纯文本，编辑说明另起行。个人通讯可写通讯人、来源类型和已知日期，具体措辞按真实来源和期刊要求填写。

~~~markdown
该条件由实验负责人确认。^{=}

---

## 引用文献说明

特殊引文 1：张某，个人通讯，2026 年 11 月 12 日。
~~~

编译后用独立的脚注编号在对应页页脚排出。它不进入 Zotero 查找、BibTeX 或文末参考文献。`inspect` 的 `special_footnotes` 会列出来自草稿的脚注。稿内定义优先，须和正文标记一一对应。旧稿可继续用 `paper.json` 的 `specials`，或从自由格式的引文说明提取明确的脚注文案后填入 `specials`。

## 编译接口

`render` 使用 Pandoc 3.x，接受 `--pandoc` 指定现有可执行文件。输出目录须是新目录，父目录已存在。模板资产和参考文献会随工程保留。无引文时可省略 `--bib`，构建选择 `--bibliography none`。

`--spec paper.json` 接收解析后的机器配置。稿首 `## Specification` 使用自然语言书写。

~~~text
python scripts/compile_paper.py inspect DRAFT.md
python scripts/compile_paper.py render DRAFT.md --spec paper.json --bib references.bib --output TASK/source/paper
~~~

配置示例。作者、单位和关键词填写单行纯文本。中文稿设置 `language: zh`。复杂的署名版式在目标模板实现。

中英双语摘要可放在同一个 `## 摘要` 中。用 `中文:` 和 `英文:` 开始各自摘要，以 `关键词:` 和 `Keywords:` 单独起行填写对应关键词。arXiv 模板会分别排出两种摘要，稿内关键词优先于配置文件。

双语图注写在同一个 `ai` 块内。以 `图注：` 填写主图注，另起一行以 `图注英文：` 填写英文图注。两行共用一个图号，其他 AI 批注仍从成品剔除。

~~~json
{
  "title": "论文题目",
  "author": "作者甲；作者乙",
  "affiliation": "机构名称",
  "language": "zh",
  "keywords": "关键词甲；关键词乙",
  "citations": {"Zotero 中的文献题名": "author2025"},
  "specials": ["第一个特殊标记对应的脚注。"]
}
~~~

`specials` 按出现顺序填写。`--normalized-only` 生成含 Pandoc 引文键和脚注的正文，期刊模板的摘要、标题与引文样式仍需接入。图片可用独立 `![替代文字](相对路径)` 或 `![[附件名]]`。带空格的 Markdown 路径写成 `<相对路径>`。用 `--vault-root` 查找该 Vault 的 `Attachments/`。找不到图、图注、引文题名映射或书目键时修正输入后重跑。代码和 `$...$`、`$$...$$` 中的符号按字面保留，Markdown 转义保持原义。普通双链、Mermaid 等 Obsidian 扩展在交付前根据作者意图转换为正式论文内容。
