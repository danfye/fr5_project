# 2026-12-23 桌面软件界面截图与报告样例（实验二，工况 B）

界面重做后的定稿截图：样式更简洁，公式用数学排版，文字只留学生用得上的。由 `tests/desk_screenshots.py OUT` 在虚拟控制器上
走完 8 步后截取，用的是真实前端（QtWebEngine，离屏渲染），不是设计稿。界面规格见
[桌面实验软件界面规格](../../../docs/frontend/桌面实验软件界面规格.md)第 3.6 节和第 4 节；重做前的截图在 [desk_ui_20261220](../desk_ui_20261220/README.md)。

| 文件 | 内容 |
| --- | --- |
| `1920x1080/01_prepare.png` … `08_report.png` | 1920×1080 下的 8 步；第 ⑥ 步有运行中、运行后两张 |
| `1366x768/*.png` | 最小窗口 1366×768 下的同样几步（运行中一张只截 1920） |
| `report_example.pdf` | 同一次会话导出的报告，经外壳同样的 `printToPdf` 打印 |
| `manifest.json` | 截图清单和 8 步的完成状态 |

实测数据来自 `tests/_virtual_controller.py`（模拟机械臂按指令运动的虚拟控制器），因此报告里的实测误差、滞后和
判定只说明界面和报告的样子，不是实机结果；实机结果见 [real_arm_20261220](../real_arm_20261220/README.md)。

重新生成：

```bash
QT_QPA_PLATFORM=offscreen ~/miniconda3/envs/fr5-local/bin/python tests/desk_screenshots.py /tmp/desk_shots
```
