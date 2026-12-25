# `atlas/` 模板数据包说明

为将 Git 源码仓库体积从 ~312 MB 瘦身至 ~6 MB，全部 **323 份** `atlas/*.cpform` 与 **57 份** `templates/batch*/**/*.cpform`（共 **380 份**原始 `.cpform` 模板，原始 256.5 MB / 压缩约 69 MB）已迁移至 GitHub Releases 附件 `PostGlass-Templates-<VERSION>.zip`。

克隆仓库后运行以下命令即可一键拉取并解压到本目录：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/fetch_templates.ps1
```

---

To keep the Git source repository lean (~6 MB instead of ~312 MB), the 380 raw `.cpform` source templates (323 under `atlas/` + 57 under `templates/`) are distributed as a GitHub Release asset (`PostGlass-Templates-<VERSION>.zip`). Run `scripts/fetch_templates.ps1` after cloning to restore them locally.
