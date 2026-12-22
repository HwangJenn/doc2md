# doc2md

`doc2md` 是一个用于将附件文档忠实还原为可编辑 Markdown 的 skill。它面向
PDF、PPTX、DOCX、RTF 和 ODT 文档，重点保留章节结构、图片、表格、公式、
脚注、参考文献和对象间的交叉引用。

转换遵循“只转换、不翻译、不总结、不改写、不删减”的原则。无法可靠识别的
内容会明确标记为无法识别，不会猜测或补写。

## 核心能力

- 按页或按文档重建正文，并保留原始章节层级
- 保留图片、表格、公式、脚注和参考文献
- 为图片、表格、公式、参考文献和章节建立可跳转锚点
- 保留原编号、原文措辞、原文缺陷和识别异常
- 对 PDF 的版面、文本层、矢量图和表格进行分步探测与校验
- 为每个源文件生成独立目录、Markdown 正文和转换报告

## 支持格式

| 格式      | 处理方式                                                  |
| --------- | --------------------------------------------------------- |
| PDF       | 文本层提取、版面探测、图像/矢量图渲染、表格重建、可选 OCR |
| DOCX      | 按标题样式重建层级，提取表格和内嵌图片                    |
| PPTX      | 每页生成独立章节，保留层级、图片和演讲者备注              |
| RTF / ODT | 先通过 LibreOffice 转为 PDF，再按 PDF 流程处理            |

扫描件 PDF 需要 OCR；若当前环境无法可靠完成 OCR，应在转换报告中说明，
不能编造文字。

## 目录结构

```text
doc2md/
├── SKILL.md                  # skill 的主指令与完整转换流程
├── README.md                 # 项目说明
├── scripts/
│   ├── pdf_probe.py          # PDF 页面与文本/图片/矢量图探测
│   ├── pdf_figures.py        # 图片区域提案、裁剪和总览图生成
│   ├── pdf_regions.py        # PDF 区域表格草稿重建
│   └── verify_md.py          # Markdown 质量检查与文本覆盖检查
└── references/
    ├── pitfalls.md           # PDF/DOCX/PPTX 版面还原实测经验
    └── report-template.md    # 转换报告模板
```

## 环境要求

脚本需要 Python 3，并使用 PyMuPDF 读取和处理 PDF：

```bash
python -m pip install pymupdf
```

按需安装其他依赖：

```bash
# 顽固表格
python -m pip install pdfplumber

# Word / PowerPoint
python -m pip install python-docx python-pptx

# 图片总览图的可选依赖
python -m pip install pillow
```

RTF / ODT 转 PDF 需要本机可用的 LibreOffice，并能执行：

```bash
soffice --convert-to pdf <源文件>
```

## 使用方式

### 作为 skill 使用

将本目录作为 `doc2md` skill 提供给支持 skill 的 Copilot/Agent 环境，并在用户
附带 PDF、DOCX、PPTX、RTF 或 ODT 时请求使用该 skill。skill 的完整执行规则、
转换顺序和交付要求见 [SKILL.md](./SKILL.md)。

### 单独运行辅助脚本

以下命令均从 `doc2md/` 目录执行。

#### 1. 探测 PDF

```bash
python scripts/pdf_probe.py <pdf> --pages 1-6 --blocks --links
```

该命令输出页数、每页字符数、位图数量、矢量绘图数量、文本块坐标、字号、
图注候选和链接。可通过 `--size` 调整正文字号阈值。

#### 2. 提取 PDF 图片

先生成候选区域：

```bash
python scripts/pdf_figures.py <pdf> --auto --write-spec figures.json
```

再检查并手动修正 `figures.json`，然后裁剪：

```bash
python scripts/pdf_figures.py <pdf> --spec figures.json \
  --out images --dpi 300 --contact
```

`--contact` 会生成 `_contact.png` 总览图，必须目视检查裁剪边界；确认无误后
删除该总览图。若图注位于图上方，使用 `--caption-above`。

#### 3. 重建 PDF 表格

```bash
python scripts/pdf_regions.py <pdf> <页码> <y0> <y1> \
  --x0 <左> --x1 <右> --header
```

脚本会将区域中的文本词聚类为行和单元格，并输出 Markdown 管道表草稿。
使用 `--raw` 可查看词坐标；使用 `--gap` 和 `--tol` 调整水平和纵向聚类。
表格草稿仍需与渲染页面逐项核对。

#### 4. 检查 Markdown

```bash
python scripts/verify_md.py <md> --pdf <pdf> --images-dir images

```

质量检查包括：

- 标题层级跳跃
- 锚点重复或为空
- 内部交叉引用是否断链
- 图片路径、图片文件和替代文本
- 行内数学定界符是否成对
- 管道表列数是否一致
- 与源 PDF 的词级覆盖情况

硬检查失败时，脚本退出码为 `1`；修正后必须重新运行，直至通过。

## 产物约定

每个源文件在项目根目录下生成一个独立目录。若目录已存在，则依次使用
`<源名>_2`、`<源名>_3` 等名称。

```text
<项目根>/<源名去扩展名>/
├── <源名>.md
├── images/
│   └── fig-001.png
└── conversion_report.md

```

- `<源名>.md`：转换后的正文
- `images/`：图片资源
- `conversion_report.md`：源文件、数量、图片清单、异常、偏差和质检结果

报告模板见 [references/report-template.md](./references/report-template.md)。

## 质量与边界

- 不拿截图代替表格，也不丢失图片、表格、公式、脚注和参考文献
- 不修正原文错字、重复词、孤立符号或文本层乱码
- 图内文字、已删除的页眉页脚和断词产生的碎片可能出现在覆盖率缺失列表中
- 双栏 PDF、复杂合并单元格、表格符号和图注位置需要人工目视核对
- 位图、矢量图和文本层混合的 PDF，应先用探测脚本判断处理方式
- 复杂版面和表格处理的实测经验见
  [references/pitfalls.md](./references/pitfalls.md)

## 许可

[LICENSE](./LICENSE)