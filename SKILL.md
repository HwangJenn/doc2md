---
name: doc2md
description: 把用户附带的文档（PDF/PPTX/DOCX/RTF/ODT，可多个）逐页还原为 Markdown：保留章节层级、图片、表格、公式、脚注与参考文献，为图/表/式/文献建立可跳转锚点，并输出转换报告与质量校验结果。当用户要求“转成 Markdown”“PDF 转 md”“论文转 md”“提取文档内容”“还原版面”“把 PPT/Word 转成 md”，或需要把附件文档整理成可编辑 Markdown 时使用。
---

# doc2md

把附件文档还原成保真 Markdown。每个源文件一个独立目录，落在项目根目录下。

## 铁律

- 只做转换：不翻译、不总结、不改写、不删减。
- 不猜内容：确实读不出时写 `[无法识别: 原文位置/原因]`。
- 不拿截图代替表格；不丢图片、表格、公式、脚注和参考文献。
- 保留原编号，只补锚点和链接，所有偏差都写进报告。

## 流程

### 1. 路径

- 源文件：用户消息里的附件路径，不要让用户再提供路径。
- 输出：`<项目根>/<源名去扩展名>/`；已存在则用 `<源名>_2`、`<源名>_3`，非法字符换成 `_`。
- 目录内固定三件：`<源名>.md`、`images/`、`conversion_report.md`；不要把产物散落在项目根。
- 依赖：`python -m pip install pymupdf`（顽固表格加 `pdfplumber`，Word/PPT 加 `python-docx`、`python-pptx`）。

### 2. 先探测 PDF

```bash
python scripts/pdf_probe.py <pdf> --pages 1-6 --blocks --links
```

动手前先看：页数、每页 chars、`images` 与 `vector_drawings` 数量、带字号的块坐标（BODY vs small）、图注块、链接。

- `chars ≈ 0` → 扫描件，需 OCR；做不到就在报告里说明，不许编造文字。
- `images = 0` 但 `vector_drawings` 很大 → 图是矢量绘制，必须按矩形渲染，不能当位图提取。
- 表区域 `get_text` 几乎为空而 `vector_drawings` 密集 → 表格文字被转成了轮廓，`pdf_regions.py` 无效，只能渲染后人工转写（见 pitfalls 14）。

### 3. 重建正文

整篇导出，再改写成 Markdown：

```bash
python -c "import pymupdf, sys; d=pymupdf.open(sys.argv[1]); [print('=== PAGE', i+1, '\n' + p.get_text()) for i, p in enumerate(d)]" <pdf>
```

真正会踩的点：

- 合并断词连字符（`reward func-` + `tions` → `reward functions`），真连字符保留。
- 标题层级跟着编号走：`1` → `##`，`4.1` → `###`，`4.1.1` → `####`，附录 `A.1` → `###`。
- 段首加粗小标题保持行内：`**Task Description.** The Ultimatum Game …`
- 删除重复页眉页脚和页码；不重复的边栏信息（如 arXiv 竖排戳）保留一处。
- 脚注在引用处写 `[^1]`，文末给定义块。
- 行间公式 `$$…$$`，行内 `$…$`；带编号公式用 `<a id="eq-1"></a>` + `\tag{1}`。
- 货币 `$10` 必须转义成 `\$10`，否则会被当成公式定界符。
- 原文的错字、重复词、孤立符号照抄，并在报告里列出，不许顺手修好。

### 4. 图片

```bash
python scripts/pdf_figures.py <pdf> --auto --write-spec figures.json      # 出候选矩形
python scripts/pdf_figures.py <pdf> --spec figures.json --out <源名>/images --dpi 300 --contact
```

`--auto` 找每个 `Figure N:` 图注，给出“正文栏宽 × 从上一正文块底部到图注”的矩形。随后**必须看** `_contact.png` 总览：

- 裁进正文或页眉 → 上调 `figures.json` 里的上边界；
- 图注、坐标轴、图例被切 → 放宽矩形；
- 图注在图上方 → 用 `--caption-above` 重跑。

手改矩形、重裁，交付前删掉 `_contact.png`。启发式不可信，目视核对是硬步骤。

命名与标记：`images/fig-001.png`… 按出现顺序，`<a id="fig-N"></a>`，alt 用原图注原文，链接 `[Figure 1](#fig-1)`。图内嵌的位图随整块渲染一起出来，不要拆成多张。

### 5. 表格

```bash
python scripts/pdf_regions.py <pdf> <页> <y0> <y1> --x0 <左> --x1 <右> --header [--gap 9] [--raw]
```

它把词聚类成行和单元格并打印管道表，只是草稿。要对着渲染页核对：跨列表头、单位、(✓)/(X) 之类符号、文本层乱码的数字。

- 表格前放 `表N 表题` 与锚点；保留单位、表注、行列顺序。
- 合并单元格：拆成多个管道表并保持语义，报告里说明拆法。
- 某张“Figure”的内容其实是数字网格：图照常保留，在图注后补一张转写表并标明是转写；被截断的值不许补全。
- 单元格里的竖线转义为 `\|`。
- 表体取不到文字时（轮廓化），渲染 300 dpi 裁剪逐格转写，关键数值换高 dpi 复核；不要因此省略表格。

### 6. 锚点与交叉引用

动笔前先建登记表：对象 → 原编号 → 锚点 → 目标。

- 锚点 `<a id="fig-1"></a>`、`tab-1`、`eq-1`、`ref-1`、`sec-4`；小写、唯一、一个对象一个，只给真正被引用的对象建。
- 保留原文措辞再加链接：`[Fig. 2](#fig-2)`、`[Table 1](#tab-1)`、`[Sec. A.4](#sec-a4)`、`[式(3)](#eq-3)`。
- 参考文献：保留原顺序与原格式；原文无编号就按序新增编号，并在报告标注“新增编号”。作者年份制引用只加链接、不改显示文字。

### 7. 报告

按 `references/report-template.md` 填 `conversion_report.md`：源文件、时间、产物清单、数量统计、图↔页↔文件对照、表格处理说明、公式/OCR 异常、交叉引用映射、删除的页眉页脚、保留的原文缺陷、质检结果。

### 8. 质检门

```bash
python scripts/verify_md.py <md> --pdf <pdf>
```

硬失败（断链、锚点重复、图片文件缺失、`$` 不成对、管道表列数不齐、标题跳级）必须修完再交付。覆盖行列出仍缺失的原文词：图内文字、删掉的页眉、连字符切分词属正常，其余就是漏文。

批量链接化（`Fig. N`→`#fig-N`、`[N]`→`#ref-N`）之后**必须重跑**质检：`images: N references` 要等于图总数，小于就是 alt 文本被链接污染、图片源被替换成了 `#fig-N`（修法见 pitfalls 19）。

交付时给目录、md、图片目录、报告路径和一句统计摘要；用 present_files 呈交 md 与报告，不在回复里复述转换过程。

## 其他格式

- **DOCX**（`python-docx`）：标题样式 → `#`/`##`，表格 → 管道表，内嵌图 → PNG，脚注与题注保留，再走 4–8 步。
- **PPTX**（`python-pptx`）：每页 `## 第N页：标题`，页内层级顺延，演讲者备注写 `> 备注：…`，图片 → PNG。
- **RTF / ODT**：先转 PDF（`soffice --convert-to pdf`），再按 PDF 路线处理。

边界、表格或文本层出问题时，读 `references/pitfalls.md`。
