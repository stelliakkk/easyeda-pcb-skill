# 教学案例 · 5 V LED 指示电路

[网表](../skills/easyeda-pcb/examples/indicator/netlist.json) · [连通快照](../skills/easyeda-pcb/examples/indicator/board.json) · [开路快照](../skills/easyeda-pcb/examples/indicator/open.json)

**任务提示词**

> 用 $easyeda-pcb 只读比较这两份 PCB 快照，共用同一张网表。指出哪个网络断开、在哪一层、相邻焊盘和线段的编号、实际铜间距，并解释能否确认投板。不要启动客户端或修改工程。

## 设计意图

```text
J1.1 (+5 V) ──┬── R1 1 kΩ ── LED_A ── A D1 K ──┬── J1.2 (GND)
              └───────────── C1 10 µF ──────────┘
```

假设指示灯正向压降 2 V，额定供电 5 V，名义电流为 (5 − 2) / 1000 = 3 mA，电阻耗散约 9 mW。教学模型不含真实订货料号、温度与容差，装板前还要核 LED 极性、限流、输入保护、封装和 MLCC 有效容量。

| 位号 | 数量 | 功能 |
|---|---:|---|
| J1 | 1 | 两针电源输入，1 脚接 5 V |
| C1 | 1 | 10 µF 输入储能 |
| R1 | 1 | 1 kΩ 限流 |
| D1 | 1 | 红色 LED，物理 2 脚为阳极、1 脚为阴极，按本例定义 |

![连通和断路的铜几何对照](indicator.svg)

双层教学板的平面单位是 mil，图示顶层焊盘和走线。板框 1000 × 500 mil。网络 LED_A 的 T3 宽 16 mil，圆端半径 8 mil。正常终点在 (820, 300)。断线版只把终点横坐标改为 730。D1.2 旋转后的焊盘左边缘在 x = 797，因此两段铜之间相隔 797 − 730 − 8 = 62 mil。网名相同仍会断路。

## 复现

从仓库根目录进入技能目录后运行。

```sh
cd skills/easyeda-pcb
python -B -X utf8 scripts/schem.py bom examples/indicator/netlist.json
python -B -X utf8 scripts/check.py examples/indicator/board.json --netlist examples/indicator/netlist.json --json
python -B -X utf8 scripts/check.py examples/indicator/open.json --netlist examples/indicator/netlist.json --gate --json
python -B -X utf8 scripts/check.py examples/indicator/board.json --netlist examples/indicator/netlist.json --gate --json
```

| 数据与范围 | 预期结果 |
|---|---|
| board.json 局部检查 | PASS。13 个铜对象、3 个网络、8 个焊盘编号。 |
| open.json 整板门禁 | BLOCKED，退出 1。CU-OPEN 定位 LED_A 的 R1.2 与 D1.2。 |
| board.json 整板门禁 | INCOMPLETE，退出 2。缺少真实原生及人工核验报告。 |

三份输入均从零构造，板图是样例坐标示意。数据只供工具教学，未经原生 ERC/DRC、独立 CAM、实物打样或电气测试。
