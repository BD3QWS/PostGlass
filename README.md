# 邮境 PostGlass 0.9.44

原生 Windows C++17 / Win32 / GDI+ 邮政单式、条码、营业柜台机打模拟与日戳打印工具。ModernPreview 安装包包含 **x64** 和 **ARM64** 双架构，精简至 **6.71 MB**（编译索引 279 套单式，328 页纯矢量图件总册随 GitHub Release 独立提供）。

> **合规提示**：软件内自动生成的单号与营业柜台机打示例仅用于排版校样、打印测试与架空邮政仿真创作。正式交寄请务必使用中国邮政或万国邮联实际签发的业务号段。

## 下载与使用

前往本仓库 **[Releases](https://github.com/BD3QWS/PostGlass/releases)** 下载 `v0.9.44`：
- `PostGlass-0.9.44-ModernPreview-Setup.exe`（6.71 MB，双架构安装器）
- `PostGlass-0.9.44-Atlas-328p.pdf`（328 页 1:1 纯矢量图件总册，含 4 大类书签目录）
- `PostGlass-0.9.44-Plates-PNG.zip`（328 张分类 PNG 图版 + 营业柜台机打与 24 枚业务副戳样张）
- `PostGlass-0.9.44-QA-Acceptance.zip`、`PostGlass-0.9.44-Catalog-279.csv` / `.md`、`SHA256SUMS.txt`

## 0.9.44 核心特性与更新

- **279 套全品类 1:1 矢量单式**：覆盖国内邮件业务单式、国际及台港澳与 UPU（CN / CP）单式、特种/汇兑/报刊及历史档案单式；启动默认加载精绘预印单式 `邮 1101 甲`（懒加载启动耗时 ~5 ms）。
- **营业柜台机打模拟（12 款）**：支持切换“常规规整模式 / 营业柜台机打模式”、真实套打微偏、`Ø25 mm` 电子日戳及条码标签下联贴纸；严格遵循**纯手写勾选框打叉 `×`、纯机打勾选框打星号 `*`** 规范（机打收据联保留 `计重重量:XXX克(*)`）。
  - `邮 1101 甲 / 乙 / 丙`（`hd-018` / `020` / `022`）：对照闲鱼未撕开最新款实拍（含山东首发 `XC` 号段 `邮 1101 甲`、`SA` 版 `邮 1101 乙`、`8810` 版 `邮 1101 丙`）1:1 精修——逆时针 90° 竖排 `邮件/编号` 置于左侧单号正下方、左单号偏高而竖排条码与右单号齐平偏低、模切虚线落在条码左起 ~26% 处，并补齐 `018` / `020` 背面左缘背衬切缝与右下角查件二维码（全部 8 个正面条码与背面二维码均通过 `zxingcpp` 400 DPI 扫码校验）。
  - `平信条码`（`hd-017`）与 `约投挂号条码签`（`hd-022`）：支持一键“生成单号”，按国标 `4-4-4-1` 分段显示加粗 Arial 明文。
  - `邮 1106 甲`（`hd-026` 11183 三格版 / `hd-321` 11185 四格版 / `hd-320` 62×127mm 收据联）：按实物修正窄右联比例与动态机打排版。
  - `邮 2102` / `邮 2102T`（`hd-248` / `317` / `251`）：`No.` 单号与寄达地无缝拼接居中、按实拍校准 `36.0 × 12.4 mm` 机打方框及 `bureau d’origine` 基线对齐。
- **日戳与 24 枚业务副戳**：内置常用圆形日戳、纪念/风景戳、照片提线及 24 枚业务副戳（含实测 `36 × 8 mm` 扁长形 `已提示用户保价` / `用户自愿不保价`）。
- **界面体验优化**：顶栏按钮与精炼标题留足间距无重叠；未填单号的横/竖排条码框与二维码框在编辑态显示跟随旋转的柔和占位图与输入提示；安装包剥离冗余大 PDF 实现极速下载。

主窗口默认跟随 Windows 应用颜色，可在设置中固定浅色或深色。填写单据时，点「转到单号栏」可保留当前输入并定位本面单号，点「生成单号」生成排版示例或校验已有号码。

原生 Windows C++17 / Win32 / GDI+。ModernPreview 包含 x64 和 ARM64，XP x86 需另行构建和实机验收。

CP 74 与 CN 06 使用相同的粉红纸色（#FADADD），合成时条码区保留白底。使用粉红色原纸请关闭模拟彩底。导出菜单显示 CSV 批次条数，选择「清除当前 CSV 批次」会保留当前表单内容和拼版设置，回到单份同号模式，不修改 CSV 源文件或历史。自定义承印纸的尺寸或方向与驱动不一致时，预览会提示并阻止打印。离线导出不受影响。

## 0.9.30 试用说明

面单库直接输入名称或编号，Ctrl+F 定位搜索，Enter 打开首项。工作台选择“填写单据”可收起或展开实时预览。历史记录在应用内打开，双击记录前请核对打印机与纸型。

工作台选择“日戳/印章”。自绘图案支持透明 PNG 或基础路径 SVG。SVG 请先转曲并展平渐变、遮罩及外部资源。单次直接导入上限 6 MB，PNG 上限 800 万像素。选择“独立印章”可隐藏外框，取消勾选可把图案放进纪念戳。宽度按毫米，偏移每格 0.1 mm，缩放 30–200%，旋转 ±360°。染色使用六位 RGB。照片提线支持浓度 ±100 和粗细 ±3。修改原照片的提线参数需要在当前编辑会话进行。保存的图案和变换随打印历史备份。包含 PNG 的 PDF 保留透明图像，纯矢量 SVG 导出只接受矢量图案。

## 目录与版面

316 份图鉴源文件和旧版模板经合并、去重后，发布索引共 274 项。默认面单库 247 项，另有 27 项参考资料。44 项包含第二面，其中 9 项为独立联次。历史作业保留当时的模板。可用“邮1101”“邮 1101”“CN08”“CN 08”搜索。索引在启动时读取，底图在打开时解压，旧 SVG 仍可读取。

0.9.27 合并 CN 23 的 2025 版背面和邮 1224 展开图。邮 1224 背面原件为 250×140 mm 展开结构示意，正面为 220×120 mm，展开图仅供查看。旧版 CN 23 背面仍保留在图鉴源文件中。

升级和卸载按 0.9.25 的安装清单检查相对文件名、长度、CRC32，只清理内容匹配的旧散装模板。不沿目录联接递归清理，不删除未知文件。若安装目录中有用户自行保存或修改的模板，请将其复制进个人资料模板目录。存在编译索引时软件不扫描旧安装模板目录。

## 填写与批印

- 普通拖动平移放大的画布，Ctrl + 滚轮缩放。点「＋补填」后才可框选新栏。标定器导入 CPFORM 时创建副本，选择框后拖动或调整右下角。
- 填单支持保存 JSON、清空、按栏目名复用通讯录。CSV 用 UTF-8，首行用不重复的中文字段名或字段键，每行一条，最多 1000 条。批印选择套打或合成、同号、1 份。可直接按行列拼版，末页未用格留空，整个批次只建一条含模板和所有行的历史记录。历史和地址簿包含个人信息，备份请妥善保管。
- CN 04 可使用 tracking_number 列，示例 RR000009013CN。连号模式按起始值递增，和 CSV 分开使用。自定义模式仅供模拟排版。校验成功不代表已获邮政分配，S28 电子邮资内容须由邮资系统提供。
- 大纸模式支持设置行列、间距和裁切线。CN 04 实寸 74×30 mm，A4 纵向可排 2 列 5 行。彩色纸选仅印油墨，在白纸上模拟纸色时再开启铺色。可导出矢量 PDF 和 300/600 DPI PNG。

## 导出与拼版

在工作台的导出菜单中选择「纸张与拼版设置」，选择左上角或居中，指定 A4、A3 或自定义宽高（毫米）。设置行列和间距后选择「实寸 PDF · 当前纸张拼版」。无需安装打印机。连号模式的份数表示页数，例如 3 份、5 行、2 列生成 30 枚。CSV 模式按记录数自动分页。也可以直接选择「正反两面 · 实寸 PDF」或「当前单式 · 矢量 SVG」。在实体设备上输出自定义纸型前，须将驱动设成一致尺寸。预览展示第一页。

## 构建与回归

打包脚本自动生成 catalog-index.json 和两个共享矢量数据文件。更换图鉴后须重新核对图框，再运行 tools/normalize_catalog.py（依赖 pypinyin 0.55.0）。保留 archive 中导入所需的源文档。以下验证使用 out/phase6-x64 的两个可执行文件、Microsoft Print to PDF 及 Python 的 PyMuPDF、Pillow、NumPy、zxing-cpp 等依赖。

~~~powershell
python tools/build_catalog.py out/compiled26
python tools/check_hd.py --fresh
python tools/workflow_gate.py
python tools/phase1_check.py
python tools/barcode_gate.py
python tools/export_gate.py
python tools/verify027.py
python tools/verify028.py
python tools/startup028.py
~~~

## 大纸原尺寸打印

选择单式，进入打印预览，选好打印机后点「使用较大纸张按原尺寸打印」。选择左上角或居中，选择 A4、A3 及方向，其他纸型可先在驱动选择再用「当前驱动纸张」。X 向右、Y 向下为正。偏移按 0.1 mm 输入，与全局及设备偏移相加。此模式锁定 100% 并忽略缩放校准。确保单据和印刷内容均在可打印范围。二次套打请使用同一方向、同一纸型及相同定位。切换回「匹配单式纸张」恢复常规打印。PB 汇 06 先点「确认实物尺寸」填写实测宽高。017 是纯条码签，需要号码。固定版面提供可选短注。

在可写工作目录运行 PostalLabelStudio.exe --verify-large-paper 会在独立目录 PostGlass-PDF-进程号中生成测试历史及 9 个 Microsoft Print to PDF 作业。用 python tests/verify_sheet099.py 测试目录 检查位置和图层，依赖 PyMuPDF 和 Pillow。

## 0.9.8 汇兑单与填写入口

工作台点「填写单据」，可逐项填写或导入 JSON。固定版上的短注是可选附加内容。图鉴 188–193 对应三款汇兑单正背面，见[三模式检查图](tools/qa_compare/remittance098.png)。

## 0.9.7 历史管理和资料迁移

在「历史记录」里输入 YYYY-MM-DD 格式的起止日期，两个日期都包含当天，留空表示不限制。关键词与日期可以叠加筛选。「全选」仅选择当前匹配项。按 Ctrl 或 Shift 多选后点「删除所选」，或者点「清空历史」删除包括隐藏项在内的全部历史和快照。两种操作都会要求确认，删除后无法撤销。CSV 导出范围是全部匹配项，不限于选中行。CSV 为 UTF-8，适合表格查看，不包含快照，不能代替备份。

在「设置 → 存储管理 → 备份资料」保存单个 .pgbackup 文件。包含资料目录下的 .cpform、PrintHistory 中的 .pgjob 和新旧校准配置，不包含资料目录外的文件、缓存、程序自带模板、驱动或本机路径。外部模板请先复制到个人资料目录。格式为邮境专用未压缩包，带 CRC32 完整性校验。CSV 和备份均未加密，可能包含姓名、地址及电话，请放在受保护的位置。

换电脑后安装 0.9.7 或兼容版本，在「设置 → 存储管理 → 恢复资料」选择可信的备份包并确认。程序保留本机资料路径，合并文件并替换同路径文件，恢复前建议另存一份现有资料。完成后从面单库重新选择模板。打印机按 Windows 设备名匹配，新设备名称不同需重新校准。旧历史的打印机信息仅用于查看，重打请核对打印设备。

## 0.9.6 打印历史

点击左侧「历史记录」即可按日期、模板、打印机、单号或已填内容搜索，选中条目可查看详情。双击条目或点击「重新打印」恢复当时的模板快照、数据、模式、页面、日戳和份数。请核对当前打印机、纸型与校准参数，确认后再提交。PB 汇 06 需要重新确认实物尺寸。

只有 Windows 打印管线成功结束提交后才写入历史。「已提交」不代表实体打印机已出纸。取消或提交失败不会生成成功记录。打印后若保存失败，程序单独提示，避免重复打印。

记录保存在个人资料目录的 `PrintHistory` 中，每个 `.pgjob` 含完整模板和未加密的业务数据，按个人资料保护并定期备份。大幅底图会增加占用。空白打印及校准页不保存填写值。将独立的 `.cpform` 放到资料目录的 `Templates` 下，程序重新启动后会自动发现。

「面单库 → 高清图鉴」首次打开时载入用户提供的 294 张图样。可按编号、名称或 PDF 页码搜索，按 Ctrl+F 打开搜索框，用滚轮或 Page Up / Page Down 翻页。「仅可打印」筛选当前库中可出纸的记录。「原版 PDF」使用系统阅读器打开完整 182 页图鉴。图鉴里的 UPU 单证、制图样例和示例条码独立供查阅。

图鉴中 163 张开放打印，其中 119 张带动态字段（017 为纯条码，须填入号码），44 张固定版支持选填短注，另 30 张在「参考资料」中单独查看。[逐张状态](tools/qa_compare/hd098.md)。重建图鉴后运行 python tools/promote_hd.py
python tools/review_base_014.py 更新主库 32 款，再运行 python tools/check_hd.py 和 python tools/hd_inventory.py。进入带正反面的正面模板后可在工作台切换。纸张规格来自用户图鉴。图鉴文件与独立矢量图样在 `atlas/`，使用 `python tools/import_hd_atlas.py` 从同版 `atlas/atlas.pdf` 重建。工具使用 PyMuPDF 解析图框和字形，布局或页序不同的图册需要重新校核编号、套打坐标及尺寸。


预览与打印共享毫米坐标引擎。打印时使用 Windows 选择打印机，按设备 DPI 和硬边距映射到打印 DC。驱动纸型与模板不符、图元越界或已填条码校验失败会在提交前拦截。内置模板的证据状态、条码规则及后续采集计划见 [模板说明](templates/README.md)。

## 打印与二次套打

1. 从面单库打开纸样对应的模板，工作台选择「打印预览与纸张」。面板列出纸张尺寸、推荐材质、设备类型和首入纸边，并读取打印机目前报告的纸张和方向。
2. 第一次在白纸上打印时选「空白单」。放回同一张纸后保持首入纸边和纸面，载入填单 JSON，选「填空套打」。已有预印单可直接从套打步骤开始。「完整合成」一次生成固定版式和填单数据。
3. 若驱动报告的宽或高与模板相差超过 2 mm，使用「一键匹配纸张」。程序先匹配驱动公布的标准纸型，再尝试按 0.1 mm 请求自定义纸型，最后用新 DC 复核。驱动拒绝此规格时可在「选择打印机／属性」配置实际纸型。变更仅用于当前作业配置。
4. 在同一打印机、同一纸盒中打印「校准测试页」，量取十字位置和标尺。全局和单打印机偏移以 0.1 mm 输入，正值右移／下移；缩放按 X/Y 单独以 0.1% 调整。全局与设备偏移相加，缩放相乘。预览、空白、套打和合成共享该变换。

校准保存于资料目录的 `print-calibration.v2`，沿用旧版 `calibration.v1` 的全局初始偏移。标定器可导入按实物尺寸核定的高清空白扫描件，在原件上方定位动态字段。旧版 CPFORM v1 需用原件重新标定后方可使用。

GDI 封装在 [printing.cpp](src/printing.cpp)，纸型校验和图层过滤在 [forms.cpp](src/forms.cpp)。打印前核对实际尺寸及可打印区域；驱动报告坐标使用独立 X/Y DPI 和硬边距。纸张面朝上或朝下由打印机的纸盒结构决定。 [Microsoft DEVMODEW](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/ns-wingdi-devmodew) · [DocumentProperties](https://learn.microsoft.com/en-us/windows/win32/printdocs/documentproperties) · [GetDeviceCaps](https://learn.microsoft.com/en-us/windows/win32/api/wingdi/nf-wingdi-getdevicecaps)

当前版本的自动检查覆盖双层渲染、旧模板停用及纸张尺寸校验。实体设备进纸、XP SP3 和 ARM64 仍需实机验收。

## 面单引擎

- [JSON Schema](templates/cpform.schema.json) 定义纸张、`blank_layer`、`fill_layer` 和来源记录。安装器交付磁盘上的 `.cpform` 文件，内置目录只接收通过加载检查的纯 SVG 底图。用户仍可通过「面单库 → 打开模板」打开单独的本地文件。
- `src/forms.cpp` 负责字段、打印坐标及图层切换。`src/original.cpp` 负责 GDI+ 渲染嵌入的原件位图与矢量，`src/barcode.cpp` 负责条码及校验。
- `src/form_editor.cpp` 负责导入扫描件、确认物理尺寸、定位字段及保存。离线候选工具 `scripts/prepare-original.py` 支持提取 PDF 页面矢量、直接嵌入 SVG 和校正扫描件。工具及原件预览导出的用法见 [模板说明](templates/README.md)。
- 开发机可在 CMake 配置时设置 `-DPOSTAL_FORM_TESTS=ON`，构建后运行 `ctest --test-dir <build> -C Release`。

## 目录

```text
.
├── .gitignore
├── CMakeLists.txt         Windows GUI 目标、系统库、静态运行库和 XP 链接参数
├── CMakePresets.json      xp-x86、win-x64、win-arm64
├── README.md
├── resources/
│   ├── app.manifest       平台兼容、普通用户运行和 DPI 声明
│   └── app.rc             将清单嵌入 EXE
├── scripts/
│   ├── build.ps1          调用 CMake/MSBuild 的便捷入口
│   ├── build_installer.ps1 一键构建并打包
│   └── package.ps1         检查 PE 架构与 XP 子系统，调用 NSIS
├── installer/
│   └── PostGlass.nsi       中文安装向导、原位置升级及卸载
└── src/
    ├── elevation.hpp/.cpp 固定权限操作、运行中进程的正常退出
    ├── storage.hpp/.cpp   引导文件、资料迁移校验、缓存与校准持久化
    ├── main.cpp           HWND 生命周期、非客户区、DPI、输入及呈现
    ├── platform.hpp/.cpp  API 探测、背景材质、系统动效及主题配置
    ├── glass.hpp/.cpp     GDI+ 图元、预乘 Alpha DIB、缓存背景及模糊
    └── ui.hpp/.cpp        三栏布局、页面、交互和毫米预览
```

## 技术选型

同一套 C++17 源码使用 Win32 和系统 GDI+。XP 版链接用 v141_xp 提供的 XP 兼容静态 CRT，使用 Win32 目标、`_WIN32_WINNT=0x0501`、`NTDDI_VERSION=0x05010300`、`/SUBSYSTEM:WINDOWS,5.01` 和 `/arch:IA32`。应用直接使用系统已有的 User32、GDI、GDI+ 和 Advapi32。桌面端交付为单 EXE。构建使用的 SDK、CMake、MSBuild 只装在开发机上。现代版使用 v143 和静态 CRT，分别生成原生 x64、ARM64 PE。Windows 11 专业工作站版采用相同的 Win32 接口和相应架构构建。 [Microsoft 的 XP 工具集说明](https://learn.microsoft.com/en-us/cpp/build/configuring-programs-for-windows-xp) · [Visual Studio 2022 CMake 生成器](https://cmake.org/cmake/help/latest/generator/Visual%20Studio%2017%202022.html)

| 运行环境 | 计划交付文件 | 玻璃呈现 |
| --- | --- | --- |
| XP SP3 x86、Vista、7、8、8.1 及 32 位 Windows 10 | `xp-x86` | XP 至 8.1 使用软件玻璃。Windows 10 根据系统版本尝试 Acrylic |
| Windows 10/11 x64，含 Windows 11 专业工作站版 | `win-x64` | Windows 10 1809 至 22H2 尝试 Acrylic。Windows 11 优先尝试原生圆角，22H2 起尝试 Mica |
| Windows 11 ARM64，包括对应架构的专业工作站版环境 | `win-arm64` | 同一套 Windows 11 呈现路径 |

DWM 与新版 DPI API 运行时解析。Windows 11 普通顶层窗口调用 `DwmSetWindowAttribute` 请求系统圆角和 Mica，再叠加半透明场景色与玻璃卡片。Windows 10 的 Acrylic 使用可选的动态 `SetWindowCompositionAttribute` 探测。该入口属于非公开接口，按系统构建号限定，失败时转入软件呈现。早期 Windows 11 使用系统圆角和软件场景。 [DWM 窗口属性及版本](https://learn.microsoft.com/en-us/windows/win32/api/dwmapi/ne-dwmapi-dwmwindowattribute) · [系统圆角行为](https://learn.microsoft.com/en-us/windows/apps/desktop/modernize/apply-rounded-corners)

XP、Windows 7 等系统使用顶层 `WS_EX_LAYERED`，把应用生成的低分辨率背景经可分离近似高斯滤波和双线性采样放大，再绘制半透明卡片、渐变描边、边缘高光和多层软阴影。GDI+ 写入 32 位预乘 Alpha DIB，由 `UpdateLayeredWindow` 呈现。背景仅在尺寸和主题变化时重建。软件玻璃对应用背景进行模糊；系统材质路径由 DWM 处理桌面背景。分层窗口呈现失败时，使用同一场景通过普通 `WM_PAINT` 显示。 [分层窗口呈现接口](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-updatelayeredwindow)

应用声明 Per-Monitor V2，并处理 `WM_DPICHANGED` 建议窗口矩形。布局、绘制、命中测试使用同一逻辑坐标，XP 使用 `GetDeviceCaps(LOGPIXELSX)`，在低分辨率工作区整体缩放。中文字体优先使用微软雅黑 UI，逐级尝试微软雅黑、黑体、宋体，再使用系统字体。XP 非中文系统的汉字字形取决于已安装的东亚字体。浅色默认主题、深色主题和页面切换动画偏好保存在当前用户的 `HKCU\Software\PostalLabelStudio`。 [Windows 高 DPI 文档](https://learn.microsoft.com/en-us/windows/win32/hidpi/high-dpi-desktop-application-development-on-windows)

## 构建和运行

开发机需要 CMake 3.23+、Visual Studio 2022 或 Build Tools 2022，以及“使用 C++ 的桌面开发”。在 Visual Studio Installer 的“单个组件”中按目标选择以下组件。

| 预设 | 组件 |
| --- | --- |
| `xp-x86` | C++ Windows XP Support for VS 2017 (v141) tools，配套旧版 SDK 组件，以及 Visual Studio 生成器所需的 Windows 10/11 SDK |
| `win-x64` | MSVC v143 x64/x86 C++ Build Tools，Windows 10/11 SDK |
| `win-arm64` | MSVC v143 ARM64 C++ Build Tools，Windows 10/11 SDK |

```powershell
cmake --preset win-x64
cmake --build --preset win-x64
.\out\build\win-x64\Release\PostalLabelStudio.exe
```

将预设名换为 `xp-x86` 或 `win-arm64` 即可生成对应 EXE。也可运行 `./scripts/build.ps1 -Preset xp-x86`。CMake 生成 Visual Studio 解决方案，可直接交给 MSBuild。

```powershell
cmake --preset xp-x86
msbuild .\out\build\xp-x86\PostalLabelStudio.sln /m /p:Configuration=Release /p:Platform=Win32
```

启动时加 `--software` 可在现代 Windows 上检查软件玻璃。标题区支持拖动和双击最大化，窗口边缘可调整尺寸。`Tab` / `Shift+Tab` 在控件间移动，`Enter` / `Space` 激活当前控件。

## 兼容性验收

XP 用例需要在干净的 XP SP3 x86 系统上运行 `xp-x86` 产物，核对 PE 的 5.01 子系统、导入表、启动、中文字体、窗口操作和样张预览。Windows 7 也需实测软件玻璃。Windows 10/11 应覆盖不同 DPI、跨屏拖动、主题切换及系统和软件背景。ARM64 需要在 Windows on Arm 运行 ARM64 PE。当前交付不依赖真实打印机。

此前在 Windows 11 x64、150% 缩放下验证了 Mica、软件玻璃、深浅主题、最大化和窄窗布局。当前机器未安装 Visual Studio 2022 与 v141_xp。XP 交付须使用独立的 `xp-x86` 预设并完成实机验收。

## 安装包与原位置升级

打包使用 NSIS 3.11 Unicode。在开发机将 `makensis.exe` 加入 PATH，构建三个 Release 预设，然后执行：

```powershell
./scripts/build_installer.ps1
```

安装包按原生架构选择载荷，早期 Windows 用兼容 x86 载荷。打包脚本检查发布载荷的 PE 架构，其中 XP 必须为 5.01 子系统。没有 XP 载荷时，可显式传入 `-ModernPreview -X64 <exe> -Arm64 <exe>` 构建现代 Windows 预览安装包。安装包接受 `/S`，系统权限确认仍由 Windows 管理。

中文向导依次显示欢迎页、首次安装位置、安装确认、文件进度和完成页。点选磁盘会在其根目录下使用 `PostalLabelStudio` 文件夹，也可通过「选择文件夹」打开 Windows 目录选择器。确认页显示最终路径。已有安装时直接确认原位置更新，确认页显示旧版、目标版本和原目录。自动化首次部署可用 `/S /D=D:\Apps\PostalLabelStudio`，其中 `/D=` 参数必须最后给出。

安装以 32 位注册表视图的 `HKLM\Software\PostGlass` 确定上一版本和原目录，并识别旧产品注册项。安装向导包含程序目录、独立的数据与缓存目录、附加任务和完成后启动选项。升级等待程序正常退出并在原目录替换。卸载默认保留用户文件，可明示选择清理当前账户的数据。 [安装工程目录与构建](installer/README.md)


## 设置 → 存储管理

- 首次运行的引导文件是 `%LOCALAPPDATA%\PostalLabelStudio\paths.v1`。该文件固定在本机用户配置下，使用临时文件和同卷替换保存路径。安装更新不会重写它。
- 更改位置时，程序会在选定的本地或移动磁盘父目录下管理 `PostalLabelStudio.data` 或 `PostalLabelStudio.cache` 子目录。资料树包含校准参数，也承载模板、历史库和导出文件。迁移先写入目标卷的暂存目录，核对目录清单及文件字节，通过后切换引导配置。原目录保留用于恢复。中断或目标内容冲突时，原配置仍可使用。
- 缓存可独立更改，切换后可选择清理原目录。软件玻璃背景使用当前缓存目录的位图；盘符不可用时在内存中重新生成。清理只在带有应用缓存标识的目录内执行。路径采用 XP 兼容的盘符与 MAX_PATH 接口；目录连接、符号链接及重叠的资料和缓存目录会被拒绝。

