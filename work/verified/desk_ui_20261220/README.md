# 2026-12-20 桌面软件界面截图与报告样例（实验二，工况 B）

「机械臂理论力学实验平台」实验二纵向切片的定稿截图。由 `tests/desk_screenshots.py OUT` 在虚拟控制器上走完 8 步后截取，
用的是真实前端（QtWebEngine，离屏渲染），不是设计稿。界面规格见
[桌面实验软件界面规格](../../../docs/frontend/桌面实验软件界面规格.md)第 3.6 节。

| 文件 | 内容 |
| --- | --- |
| `1920x1080/02_condition.png` 等 | 1920×1080：② 选工况、④ 理论计算、⑥ 实机（运行中、运行后）、⑦ 三方对照 |
| `1366x768/*.png` | 最小窗口 1366×768 下的同样几步（运行中一张只截 1920） |
| `report_example.pdf` | 同一次会话导出的报告，经外壳同样的 `printToPdf` 打印 |
| `manifest.json` | 截图清单和 8 步的完成状态 |

实测数据来自 `tests/_virtual_controller.py`（模拟机械臂按指令运动的虚拟控制器），因此报告里的实测误差、滞后和
判定只说明界面和报告的样子，不是实机结果；实机结果见 [real_arm_20261220](../real_arm_20261220/README.md)。

界面文字只写学生需要的内容：不显示工位、组号、工况指纹、仿真引擎、软件版本、文件路径和哈希（这些留在会话记录和数据包里）。

重新生成：

```bash
QT_QPA_PLATFORM=offscreen ~/miniconda3/envs/fr5-local/bin/python tests/desk_screenshots.py /tmp/desk_shots
```
