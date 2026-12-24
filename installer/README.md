# 邮境 (PostGlass) Windows 安装工程

```
installer/
  PostGlass.nsi             NSIS 3.x Unicode 安装和卸载
  PostalLabelStudio.nsi     兼容旧构建入口，转入 PostGlass.nsi
  installation-notice.txt   中文许可与使用说明
  make_brand.py             生成安装器图标及位图
  assets/
    postglass.ico           16–256 像素的多尺寸 Windows 图标
    wizard.bmp              欢迎页及完成页侧栏
    header.bmp              标准页顶部横幅
scripts/
  build_installer.ps1       从项目版本及架构预设一键构建打包
  package.ps1               校验架构、XP 子系统并调用 NSIS
```

## 构建

完整包需要 Visual Studio Build Tools 2022 的 `v141_xp`、Windows SDK 和 `v143` x64/ARM64 工具链、CMake 和 NSIS 3.11 Unicode。XP 载荷必须是 Win32 GUI PE，子系统为 Windows 5.01。CI 或独立构建机生成的载荷可通过 `-X86`、`-X64`、`-Arm64` 传入。旧系统使用 XP x86 载荷，Windows 10/11 在相应架构上使用原生 x64/ARM64。完整包名称为 `PostGlass-<版本>-Setup.exe`。 [Microsoft XP 工具集](https://learn.microsoft.com/en-us/cpp/build/configuring-programs-for-windows-xp) · [NSIS Modern UI 2](https://nsis.sourceforge.io/Docs/Modern%20UI%202/Readme.html)

```powershell
.scriptsuild_installer.ps1 -Makensis 'C:\Program Files (x86)\NSIS\makensis.exe'
```

仅有现代载荷时，显式使用 `-ModernPreview -X64 <exe> -Arm64 <exe>`。打包器会区分文件名，并在安装器入口检查 Windows 10/11 x64/ARM64。静默 `/S` 使用保存或默认选项，安装器和卸载器仍要求管理员权限。 [NSIS RequestExecutionLevel](https://nsis.sourceforge.io/Reference/RequestExecutionLevel)

## 首装、升级与卸载

- 首装默认 `Program Files\PostGlass`。程序目录页提供原生文件夹浏览，资料、缓存页各有浏览按钮。默认路径在首次运行时按实际登录账户解析，分别为 `%APPDATA%\PostGlass\Data` 与 `%LOCALAPPDATA%\PostGlass\Cache`。
- 安装时把初始选择写入程序目录的 `StorageDefaults.ini`。应用首先读取个人引导文件 `paths.v1`，包含旧版 `%LOCALAPPDATA%\PostalLabelStudio\paths.v1`。首次启动初始化受管理目录，并把实际位置保存到当前账户的引导文件；应用内迁移更新个人引导文件。
- 附加任务默认启用桌面快捷方式与开始菜单，文件关联和登录启动可选择开启。`.cpform` 传入已打开的邮境窗口，或随冷启动打开。Windows 已由用户选择的默认打开程序继续由 Windows 管理。
- 升级在 32 位视图读取 `HKLM\Software\PostGlass`、应用和功能卸载项以及旧版 `PostalLabelStudio` 登记；锁定原目录，等待受识别的程序正常退出后替换文件。用户路径和资料不参与覆盖。
- 卸载默认保留数据。主动取消勾选并二次确认后，在当前桌面账户的权限下清理归属标记匹配的资料和缓存目录及引导文件。程序不会扫描其他账户或递归删除程序安装目录；出现介质离线、路径异常或清理错误时会提示。
