# 单据源采集与转换

需要 Python 3.10+、PyMuPDF、Pillow、jsonschema。HTML 转换另装 Playwright，并安装 Chromium。桌面程序独立运行。

```powershell
python -m pip install -r tools/template_harvester/requirements.txt
python tools/template_harvester/harvest.py fetch tools/template_harvester/sources.json out/capture-new
python tools/template_harvester/harvest.py inspect archive/upu_reference/regulations-en.pdf
python tools/template_harvester/harvest.py convert tools/template_harvester/upu-reference.json out/upu-candidates --native out/phase5-x64/PostalFormChecks.exe --id upu-cn23-front-2017
```

1. [sources.json](sources.json) 是可复跑的起点。采集记录请求地址、响应地址、媒体类型及 SHA-256。每轮选择新的输出目录。HTML 检查列出附件链接，PDF 检查列出页尺寸、内嵌图像的原始像素和交互字段。采购规格、平台 API、开源布局示例分别存证。
2. 用转换清单记录来源文件及 SHA-256、真实尺寸的依据、版次和适用纸材。必要时记录 PDF 页码及可见印刷边界、扫描图四角。只有尺寸和材质的采购条目在总清单里保持待采集。
3. PDF 保留原始固定印刷内容。PDF 字段可用 `pdf_fields` 匹配原页标签、出现次序和实测格线。SVG 保留源字节，并核对物理尺寸或宽高比。HTML 转换离线自包含的印刷版，通过指定纸面根节点和字段选择器读取坐标。ZPL 读取 `^PW`、`^LL`、`^FN` 和已识别条码指令，使用文档注明的 dpmm 换算尺寸，再读取来源方或审定模拟器输出的带哈希 PDF。条码类型和填空框由源文档、可定位的输入节点或有坐标依据的清单给出。
4. 转换运行 Schema 校验和 Windows 应用的表单检查程序。人工审核 `*.source.png` 与 `*.preview.png`，核对印记、正文、字段与印色。源 PDF 含有未支持的裁切路径、矢量效果或混合位图时，候选保持待核。扫描件仍使用两个轴均至少 300 有效 DPI 的要求。
5. 对通过验收的中国邮政候选准备审核 JSON，填写 `operator`（`china-post`）、`master_id`、`visual_review`、`candidate_sha256` 和 `native_preview_sha256`，再运行下方入库命令。构建以批准清单为准。入库后，把总清单对应行更新为 `[已精确入库]` 并登记模板和预览。

```powershell
python tools/template_harvester/harvest.py admit candidate.cpform review.json --native out/phase5-x64/PostalFormChecks.exe
```

启用 HTML 路径使用 `python -m pip install playwright` 后运行 `python -m playwright install chromium`。也可在 PowerShell 设置 `$env:POSTAL_HARVEST_BROWSER_CHANNEL='msedge'` 选择本机 Edge。HTML 需要内嵌依赖，外部网络请求会使候选处理失败。浏览器生成含裁切对象的 PDF 时，可在 HTML 清单中显式使用 `"html_render_dpi": 600`，保留浏览器实际打印版面的位图，并检查页面内嵌位图的有效 DPI。该选项仅适用于 HTML。PDF 页内交互字段可通过 `inspect` 定位，转换前须取得已确认的空白底版。
