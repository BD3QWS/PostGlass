# 第 2–4 批矢量单式验收

PostGlass 0.9.2 的实际加载器递归扫描内置目录，读取 57 款单式及 75 个版面。第 2–4 批新增 45 款。完整印制、空白单及套打开放 50 款，IBRS 实体信封开放预印套打，合计 51 款开放打印。

| 批次 | 新增单式 | 版面 | 验收 |
| --- | ---: | ---: | --- |
| 第 2 批 · 营业收寄与清单 | 12 | 12 | [三联总览](qa_compare/batch2_overview.png) · [逐款报告](qa_compare/batch2_report.json) |
| 第 3 批 · 投递、查询与封发 | 18 | 24 | [三联总览](qa_compare/batch3_overview.png) · [逐款报告](qa_compare/batch3_report.json) |
| 第 4 批 · 汇兑、国际签条及戳记 | 15 | 19 | [三联总览](qa_compare/batch4_overview.png) · [逐款报告](qa_compare/batch4_report.json) · [日戳标准对照](qa_compare/batch4_postmark_standard.png) |

每款单式各自的 300 DPI 验收文件放在 [qa_compare](qa_compare/)。左栏使用原书样张作比对，中栏是程序渲染的空白单，右栏是叠加模拟数据的效果。独立套打层也参与坐标范围、源墨重叠及合成检查。来源裁切坐标、版面方向、印色和纸张文字保存在 [构建清单](vector_forms_remaining.json)。生成器从 PDF 提取路径及字形轮廓，对于底图中的低清图形提取二值后的墨迹轮廓。参考裁图保存在 `tools/ref_blueprints/`，程序载入的 SVG 不包含图像对象。离线检查包括 Schema、内外双份 SVG 一致性、实际加载计数和三种渲染。

## 实物资料缺口

- `汇兑 001`、`PB 汇 06`、`汇兑 002`、`汇兑 003`、`邮 2107 / CN04` 和进口欠资应收戳记框的样图没有可确认的实物规格。预览用的毫米比例不得用于出纸。CN04 的测试条码使用动态 S10 校验位。`PB 汇 06` 的低清防伪底纹未重建。
- IBRS 使用 DL 220 × 110 mm，纸材提示为 70 g/m² A 等胶版纸。屏幕蓝色近似潘通 540U，预印信封可按模板套打。多个国内复写单式只给出一个版样，纸张说明保留联数。
- 横排 `邮 1602`、`邮 1605`、`邮 1612` 按 275 × 195 mm 出纸。`邮 1616` 预览的两页代表收据和存根，纸材分别提示白色及粉红色。同一批次中的数字间隔按附录实际列载的单式编号取值。
- 300 DPI 数字检查无法代替纸张、驱动和进纸重复性的实物测试。色彩、低清源图字形和设备上的套准仍需打样验收。

## 重建与复测

以工作区根目录为起点，安装 PyMuPDF、Pillow、NumPy、OpenCV 和 jsonschema，构建包含 `PostalFormChecks.exe` 的 x64 桌面版本，将所用 PDF 的完整路径传给生成器。

```powershell
python tools/rebuild_remaining_vector_forms.py --batch 2 --domestic $domesticPdf
python tools/verify_vector_forms.py --native out/phase6-x64/PostalFormChecks.exe --batch 2
python tools/rebuild_remaining_vector_forms.py --batch 3 --domestic $domesticPdf
python tools/verify_vector_forms.py --native out/phase6-x64/PostalFormChecks.exe --batch 3
python tools/rebuild_remaining_vector_forms.py --batch 4 --domestic $domesticPdf --international $internationalPdf
python tools/verify_vector_forms.py --native out/phase6-x64/PostalFormChecks.exe --batch 4
```
