# 邮境 PostGlass 0.9.45

[![License: MIT](https://img.shields.io/badge/License-MIT-005a32.svg)](LICENSE)

原生 Windows C++17 / Win32 / GDI+ 邮政单式、条码、营业柜台机打模拟与日戳打印工具。零联网 API、普通用户低权限运行（`asInvoker`）。`ModernPreview` 安装包包含 **x64** 和 **ARM64** 双架构，精简至约 **6.8 MB**。

> **合规提示**：邮境 (PostGlass) 为独立开源工具（[MIT License](LICENSE)），并非中国邮政或万国邮政联盟官方软件。软件内自动生成的单号与营业柜台机打示例仅保证**校验位算法正确**，用于排版校样、打印测试与架空邮政仿真创作。**校验位正确 ≠ 邮政实际签发**；正式交寄请务必使用中国邮政或万国邮联实际签发的业务号段。

---

## 界面与样张预览

![邮 1101 甲/乙/丙 绿黄红边条与批号](docs/images/01-you1101-green-yellow-red.png)

![CN 04、挂信大宗、挂刷大宗与平信条码](docs/images/02-bulk-and-cn04-barcodes.png)

![邮 2102 国际挂号收据柜台机打样张](docs/images/03-counter-2102-international.png)

![邮 1106 甲 邮件交寄单机打与保价副戳样张](docs/images/04-counter-1106-parcel.png)

![标准日戳与业务副戳样张](docs/images/05-postmark-stamps.png)

---

## 30 秒上手路径

1. **下载与校验**：获取 `PostGlass-0.9.45-ModernPreview-Setup.exe` 并对照 `SHA256SUMS.txt` 校验哈希（详见下文[安全校验说明](#安装校验与-smartscreen-说明)）。
2. **安装并启动**：运行安装向导，打开主程序后默认懒加载 `邮 1101 甲`（启动耗时约 `4–6 ms`）。
3. **查找单式**：在左侧面单库直接输入编号或名称（如 `邮1101`、`CN04`、`挂信大宗`、`挂刷大宗`），`Ctrl+F` 定位搜索。
4. **填单与生成示例号**：点击「填写单据」填入内容；条码栏可点「生成单号」生成**校验位正确**的排版示例号（也可直接输入已签发号段做校验）。
5. **导出或打印**：在工作台选择「实寸 PDF · 当前纸张拼版」（支持 A4/A3/自定义大纸行列拼版，无需实体打印机），或选择「打印预览与纸张」进行 1:1 套打/完整合成。

---

## 数字口径对照表

仓库与说明中的统计数字对应不同口径，具体来源如下：

| 数字 | 含义 | 数据来源 |
| --- | --- | --- |
| **380 份** | 全部原始 `.cpform` 模板源文件（`atlas/` 323 + `templates/` 57）；已移至 Release 附件 `PostGlass-Templates-0.9.45.zip`，源码仓瘦身至 ~6 MB | `scripts/fetch_templates.ps1` |
| **281 套** | 合并去重、跳过 55 个旧版别名与 44 个 `merged_into` 项后，编译进程序的 active 单式 | `atlas/compiled/catalog-index.json` / `startup.json` |
| **254 套** | 默认面单库中开放打印的单式（另有 **27 套**参考资料仅供查阅） | `startup.json`（`visible: 254`） |
| **49 套** | 含正反双面的单式（因此 1:1 纯矢量图件总册共 **330 页**） | `atlas/` + `templates/` |
| **12 套** | 支持切换「营业柜台机打模式」的单式 | 含 `counter` 节点的 active 单式 |
| **43 款** | 条码及含条码单式（收录于独立发布的《中国邮政及 UPU 条码图鉴》） | `tools/build_barcode_atlas045.py` |

---

## 0.9.45 重点更新

- **国内与国际条码号段完整化（`YZ/T 0126` & `UPU S10`）**：
  - 国内挂号信函（`邮 1101 甲` / `挂信大宗`）：完整支持 **`XA`–`XZ`**（`XA–XM` 营业窗口、`XN–XZ` 客户自制，保留 15 位 `59` 开头数字段）。
  - 国内挂号印刷品（`邮 1101 乙` / `挂刷大宗`）：完整支持 **`SA`–`SZ`**（`SA–SM` 营业窗口、`SN–SZ` 客户自制）。
  - 国际挂号（`CN 04`）：完整支持 **`RA`–`RZ`** + `CN`（26 组全部开放校验）。
- **右侧/底部色条印制批号字段**：`邮 1101 甲`（`hd-018`）新增墨绿底白字可选 `batch_code` 字段（如 `XY12109 062 010628`，留空即新版纯绿条）；`邮 1101 乙`（`hd-020`）新增明黄底黑字可选 `batch_code` 字段（如 `SY08013 144 010307`）；`邮 1101 丙`（`hd-022`）保持洋红边条留空。
- **新增两款大宗无收据纯条码整版单式**：
  - `hd-322` **挂信大宗**（`47.5 × 21.5 mm`，4×6=24 枚整版，`信` + `XB...` + 墨绿白字批号条，一键生成默认 `XB`）。
  - `hd-323` **挂刷大宗**（`55.0 × 21.5 mm`，4×4=16 枚整版，`刷` + `SB...` + 明黄黑字批号条，一键生成默认 `SB`）。
- **`CN 04`（`hd-048`）排版升级**：顶部与底部虚线撕联改用加粗 Arial 分组间距（`RC  23 833 601  3  CN` / `RC   23 833 601   3    CN`），1:1 对照实拍。
- **外审整改（P0 / P1 / P2）**：
  - 补充根目录 [LICENSE](LICENSE)（MIT）与单一版本源 [VERSION](VERSION)（`CMakeLists.txt`、`package.ps1`、`build_installer.ps1`、`PostGlass.nsi` 统一读取）。
  - 新增 GitHub Actions CI 工作流 [build.yml](.github/workflows/build.yml)。
  - 安装向导 [installation-notice.txt](installer/installation-notice.txt) 写入开源与非官方合规提示，清理旧快捷方式名残留。
  - 将 107 个历史一次性脚本归档至 `tools/archive/`，保留核心构建与门禁脚本；为生成型 `.inc` 文件添加来源头注，为毫米坐标与校准叠加逻辑补齐中文注释。
  - 修复 README 死链，补齐 5 张实渲染预览图、口径表、30 秒上手路径、已知限制与校验位措辞。
- **内嵌 ISO 1073-2 `OCR-B` 矢量字体与 1:1 实拍几何校准**：`邮 1101 甲`（`hd-018`）绿条批号 > 条码 > 白底单号且两端超出、虚线撕裂线移至 `x = 75.80 mm` 不再穿透条码；`邮 1101 乙`（`hd-020`）黄条批号 < 白底单号 < 条码、左右平行；`邮 1101 丙`（`hd-022`）红条留空、左右单号严格等长平行且居中于条码内；`挂信大宗` / `挂刷大宗` 同步按实拍比例校准。
- **新增独立交付《中国邮政及 UPU 条码图鉴》**：含 3 页编码规则/批号解析/31 省码/S10 Mod-11 算法/规格总表，以及全部 1:1 实寸矢量条码图版（PDF + PNG zip）。

---

## 安装校验与 SmartScreen 说明

当前安装包**暂未进行商业代码签名**，首次运行 Windows Defender SmartScreen 可能提示「未知发布者」。安装前请在 PowerShell 核对 `SHA256SUMS.txt`：

```powershell
Get-FileHash .\PostGlass-0.9.45-ModernPreview-Setup.exe -Algorithm SHA256
```

确认输出哈希与 `SHA256SUMS.txt` 中对应行完全一致后再运行（点「更多信息」→「仍要运行」）。

---

## 已知限制

- 当前版本已在 **Windows 11 x64（150% DPI 缩放）** 环境完成启动、导出、400 DPI `zxingcpp` 扫码与工作流自动化验收。
- **Windows XP SP3 x86（`v141_xp`）**、**Windows on Arm（ARM64 实机）** 以及各类实体针式/热敏/激光打印机的纸盒进纸与硬边距尚未完成全机型实机验收。
- 历史档案单式与 `reference_back` 展开图仅作研究查阅，默认拦截打印。

---

## 核心功能说明

### 营业柜台机打模拟（12 款）
- 支持切换「常规规整模式 / 营业柜台机打模式」、真实套打微偏、`Ø25 mm` 电子日戳及条码标签下联贴纸；严格遵循**纯手写勾选框打叉 `×`、纯机打勾选框打星号 `*`** 规范。
- `邮 1101 甲 / 乙 / 丙`（`hd-018` / `020` / `022`）：逆时针 90° 竖排 `邮件/编号` 位于左单号正下方，模切虚线位于 `x = 75.80 mm`（清晰分隔回执与条码贴纸），`018` / `020` 背面含背衬切缝与查询二维码。
- `邮 1106 甲`（`hd-026` 11183 三格 / `hd-321` 11185 四格 / `hd-320` 62×127mm 收据联）：校准窄右联比例与动态机打排版。
- `邮 2102` / `邮 2102T`（`hd-248` / `317` / `251`）：`No.` 单号与寄达地无缝拼接居中，`36.0 × 12.4 mm` 机打方框与 `bureau d’origine` 基线对齐。

### 日戳与 24 枚业务副戳
- 工作台选择「日戳/印章」，支持透明 PNG 或转曲 SVG 自绘图案（单次上限 6 MB / PNG 800 万像素）、偏移（0.1 mm）、缩放（30–200%）、旋转（±360°）、六位 RGB 染色及照片提线。
- 内置常用圆形日戳、纪念/风景戳与 24 枚业务副戳（含 `36 × 8 mm` 扁长形 `已提示用户保价` / `用户自愿不保价`）。

### 填写、批印、拼版与导出
- 普通拖动平移画布，`Ctrl + 滚轮` 缩放；点「填写单据」支持保存/导入 JSON、清空与按栏目名复用通讯录。
- CSV 批印支持 UTF-8（最多 1000 条），可按行列、间距、裁切线拼版输出矢量 PDF 或 300/600 DPI PNG。
- 连号模式按起始值递增并自动计算校验位，与 CSV 分开使用；`S28` 电子邮资须由邮资系统提供数据。
- **CP 74 / CN 06** 使用粉红纸色（`#FADADD`），合成打印时条码区自动保留纯白底；使用粉红原纸时请关闭模拟彩底。

### 打印与二次套打校准
1. 在「打印预览与纸张」核对纸张尺寸、推荐材质、设备类型与首入纸边。
2. 白纸先打「空白单」，保持首入纸边放回再选「填空套打」；已有预印单直接套打。
3. 使用「校准测试页」量取十字偏差。全局与单打印机偏移按 **0.1 mm 相加**（右/下为正），X/Y 缩放比例**分别相乘**。
4. 校准配置保存于个人资料目录 `print-calibration.v2`，打印前严格检查物理尺寸、硬边距与条码校验位。

### 历史记录与资料迁移
- 打印提交成功后自动写入个人资料目录 `PrintHistory/*.pgjob`（包含模板快照与业务数据，未加密，请妥善保管）。
- 「历史记录」支持日期区间与关键词筛选、多选删除及 UTF-8 CSV 导出；「设置 → 存储管理」支持 `.pgbackup` 备份/恢复（带路径白名单与 CRC32 校验）及资料/缓存目录独立迁移。

---

## 构建、测试与回归

开发环境：CMake 3.23+、Visual Studio 2022 Build Tools（或 `llvm-mingw`）及 `POSTAL_FORM_TESTS=ON`。

```powershell
# 克隆精简源码仓后拉取 380 份原始 .cpform 模板包（仅运行时/打包/完整回归需要）
powershell -ExecutionPolicy Bypass -File scripts/fetch_templates.ps1

# 配置、构建并运行核心表单与条码回归测试
cmake --preset win-x64 -DPOSTAL_FORM_TESTS=ON
cmake --build --preset win-x64
ctest --test-dir out/build/win-x64 -C Release --output-on-failure

# 编译索引并运行核心门禁（需 PyMuPDF、Pillow、NumPy、zxing-cpp）
python tools/build_catalog.py atlas/compiled
python tools/check_hd.py --fresh
python tools/workflow_gate.py
python tools/barcode_gate.py
python tools/export_gate.py
```

打包安装包（需 NSIS 3.11 Unicode；未提供 XP x86 载荷时加 `-ModernPreview`）：

```powershell
./scripts/package.ps1 -Makensis makensis.exe -X64 <x64.exe> -Arm64 <arm64.exe> -ModernPreview
```

---

## 仓库目录（精简示意）

```text
.
├── .github/workflows/build.yml  Windows x64 CI（configure + build + ctest）
├── LICENSE                      MIT 开源许可
├── VERSION                      单一版本号源（0.9.45）
├── CMakeLists.txt               读取 VERSION，配置 GUI 目标与测试
├── CMakePresets.json            xp-x86、win-x64、win-arm64
├── docs/images/                 README 展示图（5 张）
├── installer/                   NSIS 中文向导与安装合规说明
├── scripts/                     build.ps1、build_installer.ps1、package.ps1、fetch_templates.ps1
├── src/                         C++17 / Win32 / GDI+ 源码及生成资源 (.inc)
├── atlas/ & templates/          模板包目录（源码仓仅含 README，运行 fetch_templates.ps1 拉取）
├── tests/                       form_checks.cpp、postal020.cpp、counter033.inc 等
└── tools/                       核心构建/门禁脚本（历史一次性脚本位于 tools/archive/）
```

## 开源许可与参考

本项目采用 [MIT License](LICENSE) 开源。内置模板与标准参考见 [templates/README.md](templates/README.md) 与 [installer/README.md](installer/README.md)。

## 共创与维护

项目由 BD3QWS 发起并维护。

**共创者**：[OpenAI Codex](https://github.com/codex)、[Google Antigravity](https://antigravity.google/)、[Anthropic Claude](https://github.com/claude)。
