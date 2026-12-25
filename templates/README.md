# `templates/` 模板数据包说明

为将 Git 源码仓库体积从 ~312 MB 瘦身至 ~6 MB，`templates/batch*/` 下的 **57 份**原始 `.cpform` 模板与中间图层素材已迁移至 GitHub Releases 附件 `PostGlass-Templates-<VERSION>.zip`。

克隆仓库后运行以下命令即可一键拉取并解压到本目录：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/fetch_templates.ps1
```

---

To keep the Git source repository lean (~6 MB instead of ~312 MB), the `templates/batch*/` source templates are distributed via GitHub Releases (`PostGlass-Templates-<VERSION>.zip`). Run `scripts/fetch_templates.ps1` after cloning to restore them locally.
