# LabScan 9.8

LabScan 是一款 Windows 离线检验报告录入工具。它从屏幕照片提取血常规和生化检验数值，按自然日整理结果，并支持手动录入血气分析的碳酸氢盐（HCO₃⁻）。

## 安装与使用

1. 在 [v9.8 发布页](https://github.com/EasonGu233/LabScan/releases/tag/v9.8) 下载 `LabScan-9.8-x64.msi`，选择安装目录和需要的快捷方式。
2. 按患者导入照片。纵向续图可分批追加。横向切换日期后，另起一批扫描。
3. 核对同日复查、冲突、疑似漏扫等提示。原图对照支持日期列对齐和同步缩放。
4. 复制结果到 Excel 或导出为 `.xlsx`。完成后切换患者，按需保存本地工作记录。

安装目录提供操作指南、异常核对说明及卸载入口。程序在本机运行，默认不保存患者工作记录。

## 从源码运行

在 Windows 64 位环境使用 Python 3.12，在仓库根目录执行：

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m labscan
```

界面使用 PySide6。图像处理使用 OpenCV 和 NumPy，本地 OCR 使用 RapidOCR、PP-OCRv5 Mobile 和 ONNX Runtime，Excel 导出使用 OpenPyXL。模型随源码提供。

## 目录结构

| 路径 | 用途 |
| --- | --- |
| `labscan/` | 应用入口和实现 |
| `labscan/ocr/` | 图像处理、OCR、表格解析和模型 |
| `labscan/data/` | 患者记录、数据核对和 Excel 导出 |
| `labscan/ui/` | 桌面界面、原图对照和交互 |
| `labscan/diagnostics/` | 模拟报告和内置自检 |
| `tests/` | 自动化回归测试 |
| `scripts/` | Windows 打包和指南生成 |
| `docs/` | 使用说明、核对规则与开发方案 |

[检验指标扩展与内置 OCR 模型微调方案](docs/检验指标扩展与OCR模型微调方案.md) 以 CRP 为例介绍新增指标的流程，并说明如何准备训练样本、评估识别效果和离线部署模型。

在仓库根目录运行测试和构建命令。

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
.venv\Scripts\python.exe -m PyInstaller scripts/LabScan98.spec
.venv\Scripts\python.exe -m scripts.build_installer
```

## 许可证

项目自有代码和文档采用 [MIT + No Capture License 1.1（MITNC-1.1）](LICENSE)。第三方依赖和模型适用各自的许可条款。
