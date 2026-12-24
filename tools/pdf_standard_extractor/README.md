# 中国邮政业务规则原件提取

## 国内邮件处理规则 2021 年 7 月版

输入是用户提供的 274 页《国内邮件处理规则（试行）2021 年 7 月版》。PDF 页码 228–274 对应印刷页码 206–252。正文三个图样分别来自 PDF 29、33、36 页。程序使用 SHA-256 记录该文件，各输出逐面保存实际裁切框和旋转角度。

```powershell
python -m pip install PyMuPDF opencv-python-headless Pillow jsonschema
python tools/pdf_standard_extractor/extract.py extract out/domestic-pdf-extract --source "<本地 PDF>"
python tools/pdf_standard_extractor/extract.py proof out/domestic-pdf-extract --native out/phase6-x64/PostalFormChecks.exe
```

- [layouts.tsv](layouts.tsv) 登记逐面检索窗口，OpenCV 在窗口内检测印刷轮廓。PyMuPDF 直接裁取原页内容，单页 PDF 存放在 `assets`，应用使用同一裁切内容导出的 600 DPI 无损 PNG。原页内嵌的低清图只会被原样渲染，无法从输出 DPI 恢复源像素细节。
- 邮 1602、1605、1612 实际转正。欠资戳记选择原页椭圆路径和原字形，排除与轮廓交叠的尺寸引线。白纸红字的生产要求作为规格记录，PDF 里的黑白显示保持原样。保价信封三种尺寸共享原文提供的一对尺图。
- 填空区由 PDF 标签、单元格和 [逐项复核的位置表](anchors.tsv) 得出。标签示例仍在固定原图内。因此部分面单仅可填空套打；样例数据完整占据图样、保价信封尺图、戳印以及缺实物尺寸的条目只供预览。无尺寸的汇兑单式按书中图样大小建立浏览坐标，应用不把它作为印刷规格。
- 正面使用顶层 `blank_layer` 和 `fill_layer`，背面使用 `back` 中的同名字段。两面共享毫米纸张尺寸。邮 1616 附页是独立存根联，应用可分别打印，另有正背面的单式支持驱动的长边或短边双面打印。
- 应用对每面生成空白、填空、合成三份验证图。图层重叠统计会报告邮 1106 乙普通包裹预制标签、邮特 2001 的原样条码，以及邮 1106 乙快递包裹样张、邮 1126 标志中的固定示例内容。有交叉的条目仅可套打或预览。
- [总预览](../qa_preview_sheet.png) 及 `extraction.json`、`render-audit.json` 审查通过后，可用 `publish --review "<审核记录>"` 将候选模板和已验证的两面预览写入内置清单。

## 国际及台港澳邮件处理规则 2022 版

附件共 150 页。附录十九位于 PDF 第 140–143 页（印刷第 133–136 页），包含 118 条目录记录。附录二十二位于 PDF 第 147–149 页（印刷第 140–142 页），第 148 页为国际商业回函信封正面制版图。背面有印刷要求的文字说明。 [逐项索引与源页范围](../../templates/INTERNATIONAL_2022_INDEX.md)

```powershell
python tools/pdf_standard_extractor/extract.py extract out/international-pdf-expanded --edition international-2022 --layouts tools/pdf_standard_extractor/layouts-international-2022.tsv --source "<本地国际及台港澳 PDF>"
python tools/pdf_standard_extractor/extract.py proof out/international-pdf-expanded --native out/phase6-x64/PostalFormChecks.exe --sheet tools/qa_preview_international_2022.png
```

- 裁切窗口取图 1 的四边。原 PDF 页带 90° 页面旋转，处理管线先统一到正向坐标。扫描图横纵按原文的 220×110 mm 标称尺寸分别映射，制版线如实保留。`assets/int-2022-ibrs-dl-front.pdf` 保留裁切内容，`ibrs-official-dimension-drawing.pdf` 保留图 1 尺寸线。
- 7 个套打字段按图 1 的许可证号位置及名址区标定，字号按原文五号配置，优先使用宋体。正面只开放套打，验收图的合成栏供核对位置。背面附件未提供图样，模板只设正面。
- [独立验收图](../qa_preview_international_2022.png) 给出原页底图、填空和合成对照。`extraction.json` 记录裁切框、PDF 页码、印刷页码、原图分辨率与附件 SHA-256。
- 七个正文图样来自 PDF 第 21、22、23、25、28 和 62 页。航空、SAL、保价戳印按来源保留黑白图像并标明印色限制。CN04 的两联在同一面，动态层在两处重复 S10 可读号码，并在条码区域生成 Code 128。CN04 与进口欠资应收戳记框的书页未给出实物尺寸，软件只用裁切区域建立浏览坐标。
- 审查并发布后运行 `python tools/pdf_standard_extractor/build_international_catalog.py out/international-pdf-expanded/extraction.json`。118 个序号保持原表顺序，并绑定附录十九目录页和本附件可核对的正文图。
