# 2026-12-24 推板推沙的 SPH 仿真（实验三）

总纲公式与仿真对照所用的力的记录，说明和结论见[推板推沙理论与仿真对照](../../../docs/experiments/推板推沙理论与仿真对照.md)。
砂的参数是假设值，没有用到实机。

| 路径 | 内容 |
| --- | --- |
| `a5_*/` | 粒子间距 5 mm，推进全程 200 mm，30 mm/s，四种深度与倾角；`a5_d50_a90_v10` 是 10 mm/s、推进 60 mm |
| `a33_*/` | 3.33 mm，推进 60 mm，四种深度与倾角 |
| `a25_*/` | 2.5 mm，推进 45 mm，竖直板两种深度 |
| `comparison.csv` | 5 mm 和 3.33 mm 结果与两种理论的对照，`zero_spacing` 行是外推到零间距的值；由 `docs/figures/make_dynamics_figures.py` 生成 |
| `predictions_alpha01.txt` | 算三维工况之前写下的预测（英文原文） |

目录名中 `d50`、`d30` 是插入深度（mm），`a90`、`a60` 是板的倾角。每个目录里：

- `case.json`：求解器的全部输入；
- `out/plate_force.csv`：每 4 ms 的区间平均力和对板尖的力矩；
- `out/plate_faces.csv`：按板面（前、背、底、侧、棱边）分列的力；
- `out/summary.json`：粒子数、步长、步数、用时。

计算在 RTX 4070 Ti 上完成。粒子文件和二维试算不入库，在 NAS 的 `project/fr5_plate_sand_20261224/`。
