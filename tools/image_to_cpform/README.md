# 历史原件图像标定与批量验收

工具在开发机运行。安装 `opencv-python-headless`、`Pillow` 和 `jsonschema`。OCR 使用单独安装的 Tesseract（`chi_sim`／`eng`），也可读取对矫正底图识别出的 Tesseract TSV。

```powershell
python tools/image_to_cpform/convert.py fetch tools/image_to_cpform/sources.json out/image-fetch
python tools/image_to_cpform/convert.py convert measured-images.json out/candidates --tesseract "C:\Program Files\Tesseract-OCR\tesseract.exe"
python tools/verify_vector_forms.py --native out/phase6-x64/PostalFormChecks.exe
```

转换输入为 JSON 数组。每项填写 `id`、`name`、`category`、本地 `source`、`source_url`、`sha256`、`mm`、`dimension_basis`、`paper_material`、`printer_type_hint`、`feed_edge`。已确认整张扫描件使用 `full_sheet_scan`，照片默认自动检测纸边，也可用 `corners_px` 指定原图左上、右上、右下、左下。TSV 坐标以矫正后的 `original.png` 为准。

- 每张图片输出矫正原图、对比度增强图、网格/建议区域预览和 JSON 证据。网格通过形态学提取，通过 OCR 题头与邻接表格定位候选字段。自动定位区须人工核对；`accepted_fields` 可传入核定字段。
- `blank_verified: true` 记录已目视确认空白原件。两轴有效 DPI 达到 300 时，工具才生成本地 `.cpform` 初稿。默认底层用矫正原图。对色彩和印字复检无疑义的原件可用 `use_enhanced_plate: true` 选择增强底图。
- 批量验收核对 Schema、批准哈希、字段坐标，逐张生成空白、套打和完整预览。文本/条码用最短测试数据验证，检查字段相交和套打墨迹与原印墨迹交叠。给定数据超长时仍须自行审阅；四张只有底图的 UPU 参考页的套打预览预期为空。通过搜索分类时可填写可选 `catalog.group`、`catalog.era` 和 `catalog.number_prefixes`。
- 原件正式入库沿用 [采集工具的人工验收流程](../template_harvester/README.md)。
