# EasyEDA PCB Skill

**让 AI 在嘉立创 EDA 专业版里按约束画板、按证据审板。** 从选型、原理图到布局布线和制造检查，一个 `$easyeda-pcb` 技能即可按任务调用。已有网表或快照可离线检查。连接客户端时优先使用内置 CLI，插件可选。

[![Tests](https://github.com/stelliakkk/easyeda-pcb-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/stelliakkk/easyeda-pcb-skill/actions/workflows/tests.yml)
[![MIT](https://img.shields.io/badge/license-MIT-21866a)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)](https://www.python.org/)

[English](README_EN.md) · [下载技能包](https://github.com/stelliakkk/easyeda-pcb-skill/releases/latest) · [安装](docs/installation.md) · [连接与排障](docs/configuration.md) · [工具手册](skills/easyeda-pcb/design.md) · [贡献](CONTRIBUTING.md)

## v2.3.0 · 高速 PCB 与局部复查

- **布局前看得见取舍。** 比较板框、器件密度和功能块之间的距离。固定连接器越界或与禁布区冲突时，规划器指出具体对象，保留原坐标。
- **布线后能沿引脚查路径。** 从芯片经串联电阻到连接器，分别列出各层线长、过孔段、跨接估算和分支余量。可单独检查一组差分线。
- **中间检查少做重复工作。** 同版输入可显式复用离线报告，重复问题按规则显示次数和首例。最终验收始终重新计算。

[各阶段的约束与帮助](#各阶段的约束与帮助) · [运行差分对示例](#检查一组差分线) · [怎样减少重复检查](#怎样减少重复检查) · [检查结果](#如何判断检查结果)

## 先看它能发现什么

下面两份新建的教学快照使用同一张网表，唯一变化是右图的 T3 缩短了 90 mil。两侧仍叫 LED_A，但走线末端与 LED 阳极之间隔着 62 mil。检查器会报告 **CU-OPEN**，定位到 R1.2 和 D1.2。

![5 V LED 教学电路的连通与开路对照，右图圈出缺失的铜](showcase/indicator.svg)

[查看原理图、BOM、坐标计算和可复现的对照实验](showcase/README.md)

## 选择使用方式

| 想做什么 | 需要准备 | 默认行为 |
|---|---|---|
| 查设计规范、计算线宽、检查网表与快照 | 本地 Python 3.10+，脚本只用标准库 | 离线工作，无需 EDA、Node.js 或网络 |
| 用 AI 操作专业版客户端 | 支持本地命令的 Agent、专业版桌面客户端和内置 CLI | 先只读核对工程与文档，再按授权操作 |
| 使用已有的实时插件环境 | 自行配置兼容的 run-api-gateway、Node.js 和本机桥接 | 显式选择插件，或主动允许在找不到 CLI 时回退 |

这是社区维护的 Agent Skill。AI 宿主根据任务调用工具并使用当前客户端 API。下载目录本身不会安装扩展、自动画整板或修改打开的文件。CLI 依赖和接口以[嘉立创专业版官方说明](https://prodocs.lceda.cn/cn/api/guide/cli.html)及本机帮助为准。

## 两分钟离线体验

安装 Python 后，在终端执行。Windows 可将 python 换成 py -3，macOS / Linux 可用 python3。已下载技能包的用户直接进入含 SKILL.md 的目录，跳过前两行。

```sh
git clone https://github.com/stelliakkk/easyeda-pcb-skill.git
cd easyeda-pcb-skill/skills/easyeda-pcb
python -B -X utf8 scripts/doctor.py
python -B -X utf8 scripts/check.py examples/indicator/board.json --netlist examples/indicator/netlist.json --json
```

看到 `offline READY` 和局部 `PASS` 后，故意测试断线版。

```sh
python -B -X utf8 scripts/check.py examples/indicator/open.json --netlist examples/indicator/netlist.json --gate --json
```

预期出现 `BLOCKED` 和退出码 1。这表示缺陷被检出。把 open.json 换回 board.json，保留 --gate，结果是 `INCOMPLETE`。教学样例没有附带真实的原生检查和生产证据。

### 检查一组差分线

继续在技能目录运行。这条命令只读取[合成快照](skills/easyeda-pcb/examples/pair.json)中的 D 组。

```sh
python -B -X utf8 scripts/check.py examples/pair.json --hs-only --group D --json
```

展开 `high_speed.D`，可见两路各长 **2.54 mm**，几何长度差 **0 mm**，顶层最小铜边距 **6 mil**。把示例复制到工作目录，将 `min_gap_mil` 从 6 改为 7，再对副本运行同一命令，就会出现 `HS-GAP` 和 `BLOCKED`。这些数字仅用于演示。

## 安装到 Codex

1. 下载 [easyeda-pcb.zip](https://github.com/stelliakkk/easyeda-pcb-skill/releases/latest/download/easyeda-pcb.zip)，或使用源码里的 [skills/easyeda-pcb](skills/easyeda-pcb)。
2. 将完整的 easyeda-pcb 文件夹放入目标项目的 `.agents/skills/`。最终应能找到 `.agents/skills/easyeda-pcb/SKILL.md`。不用把整个仓库装进技能目录。
3. 重新打开会话，明确调用 `$easyeda-pcb`。已有同名安装时先备份，避免混用新旧脚本。其他支持 Agent Skills 的宿主按其目录约定安装。

[逐步安装、校验和更新](docs/installation.md)

### 连接实际客户端

打开嘉立创EDA专业版和目标文档，从技能目录运行以下只读命令。

```sh
python -B -X utf8 scripts/probe.py
```

默认 auto 只尝试原生 CLI。若输出 selected 为 cli、comparison 为 single-document，说明已读取一个文档标识。再核对项目和页面是否与你的意图相符。多窗口用 --session 指定会话。自定义安装路径用 --cli-path 指定可信程序的绝对路径。

| 选项 | 行为 |
|---|---|
| --via cli | 限定官方 CLI，不探测插件 |
| --via auto --allow-plugin | 找不到 CLI 且未指定会话时才尝试已启动的本机桥接 |
| --via plugin | 只查询指定的插件环境 |
| --via both | 对比两路目标，任一路缺失会返回 1 |

找不到插件不影响默认模式。超时、身份不符或多个候选时不会自动换路。详见[配置与故障定位](docs/configuration.md)。

### 可以直接使用的提示词

> 用 $easyeda-pcb 只读审查我打开的 PCB。先确认工程、页面与版本，再查电源回流、铜连接、USB 差分和制造间距。按严重程度列出位号、网络、坐标、证据和未验证项。不要保存或重铺。

> 用 $easyeda-pcb 为 5 V 转 3.3 V 的降压电源做设计复核。先核对我提供的芯片手册和负载，验算反馈、纹波、电感饱和、压降和温升，指出哪些内容需要测量。

> 用 $easyeda-pcb 在指定副本中只调整 LED_A。保留锁定器件与其他走线，先建基线，逐段记录增删并回读。不能确认原操作是否完成时停下核对。

> 用 $easyeda-pcb 比较紧凑和均衡两种板框。固定接口和安装孔，先预排最拥挤的总线，说明哪些留白要给插拔、散热和回流。先给布局草案，不写入工程。

> 用 $easyeda-pcb 只复查刚改过的 USB 差分对，两个插向分别列出引脚路径、线长、过孔和支线。缺实际参考铜时标明未验证，保留完整报告。

## 各阶段的约束与帮助

`SKILL.md` 指导 Agent 如何做工程判断，脚本按输入数据计算和检查。操作客户端还需宿主调用 EDA。下表区分这三者的责任范围。

| 阶段 | Agent 应遵守的设计约束 | 工具能做什么 | 仍需工程复核 |
|---|---|---|---|
| 选型与电源 | 查具体料号、供电关系、额定值、保护、去耦与热路径 | [电源规则](skills/easyeda-pcb/references/power-safety.md)和 `rules.py` 辅助估算线宽、载流、过孔、间距与阻抗 | 数据手册适用条件、最差工况、温升与实测 |
| 原理图 | 核实封装和脚号，检查上电、复位、晶振、启动配置和接口电平 | `schem.py` 处理[电路块](skills/easyeda-pcb/references/circuit-blocks.md)、BOM、网表与[脚本 ERC](skills/easyeda-pcb/references/schematic-rules.md) | 设计意图、原生 ERC、逐引脚比对 |
| 板框与布局 | 先锁定机械件和禁区，优先保证关键出口、局部回路与插拔空间，解释大面积留白 | [规划器](skills/easyeda-pcb/references/layout-plan.md)比较矩形候选、密度、分层占比和加权距离，拒绝重号、越界和放不下的草案 | 真实板形、连接器伸出、3D 干涉及实际可布通性 |
| 布线与修改 | 逐网布关键回路，保护用户手调与锁定对象，替换走线时核实旧段归属 | `journal.py` 对账图元 ID，`check.py` 和 `connectivity.py` 检查支持的铜形、短路、断路、间距及冗余线段 | 开关回路、敏感网络隔离、未建模的复杂铜形 |
| 高速信号 | 先确定层序、参考面、阻抗和时序预算，按差分对或总线建组 | [高速模块](skills/easyeda-pcb/references/high-speed.md)检查几何长度差、最小边距、过孔数、最近回流地孔距离及实铜投影 | 失耦区、阻抗求解、传播延迟、仿真和实物性能 |
| 铺铜与泪滴 | 授权后才重铺，检查孤岛、铜颈、热焊盘和回流 | [泪滴工具](skills/easyeda-pcb/references/teardrops.md)支持按网预览、在副本生成和撤回，另可核对导出的铜层轮廓 | 核查有效对象、原生 DRC、飞线与真实铜层 |
| 丝印与外观 | 同面同功能组比较对齐，检查位号归属、极性、1 脚、接口方向、过孔与开窗 | 自动筛查部分器件的对齐、间距和旋转异常 | 双面丝印可读性、Logo 构图与整板视觉，当前不提供全自动丝印排版 |
| 制造与交付 | 依照实际板厂工艺核对叠层、孔环、DNP、钢网及装配文件 | `gerber_check.py` 清点文件，`evidence.py` 核对[验收登记](skills/easyeda-pcb/design.md)及文件指纹 | [板厂 DFM](skills/easyeda-pcb/references/dfm-assembly-rules.md)、独立 CAM 提网、装配和功能验证 |

### 高速模块的适用范围

- MIPI、USB HS、Flash、SDIO 等接口使用项目自己的限值。给出实际铜层中心深度、信号层与地参考层映射、起止焊盘及串联器件。USB-C 的两个插向应分别声明。
- 支持由直线段和过孔构成的树状网络，端点为贴片焊盘。同号多焊盘可指定坐标。路径外线长为合计值，最长残桩需另查。弧线、环路、通孔端点和多参考域另行复核。
- 检查参考平面需要最终实铺铜及所有挖空。仅有铺铜轮廓时保持 `UNKNOWN`。投影跨多块铜或反焊盘时可能提示复核。孔距本身无法证明回流一定连续。
- 从旧版升级时，声明了 `diff_pairs` 或 `requires_high_speed` 的快照需补充 `high_speed` 路径和约束。整板验收还需在 `checks.high_speed` 登记独立复核证据。

### 怎样减少重复检查

| 本次变化 | 建议验证范围 |
|---|---|
| 只移了文字或 Logo，铜和焊盘不变 | 核对字号、开窗、过孔和可读性，沿用已有走线几何结果 |
| 移动器件或修改一组高速线 | 复查引脚、邻网间距、参考面和改线记录，用 `--hs-only --group 组名` 限定高速计算 |
| 变更叠层、网表、封装、规则或铜区 | 重新判断受影响的组及共用参考面，影响不明时扩大检查 |
| 工程冻结 | 用完整快照执行 `--gate`，不接受 `--reuse` 或局部分组 |

```sh
python -B -X utf8 scripts/check.py snapshot.json --brief --report stage.json --reuse
python -B -X utf8 scripts/check.py snapshot.json --netlist netlist.json --gate --evidence evidence.json --brief --report final.json
```

将示意路径替换为工程目录中的文件，改线时附加 `--journal journal.json`。`--brief` 只压缩控制台，`--report` 保留全量结果。`--reuse` 仅复用指定报告中输入文件、规则、脚本、解释器和检查范围都匹配的结果，包括失败和未知项。编辑器发生变化后先刷新快照。工具不会在后台监控 EDA。

### 操作安全与可选工具

审板默认只读。批量写入前核对会话、工程和文档标识，确认可恢复。批内逐网记录，批后合并回读。一次只用一个通道写入。断线或超时先核对实际对象，只补明确缺失的部分。恢复任务时先查最后成功批次和未决问题。

生成泪滴需 Shapely 2.x，已验证范围限专业版 4.1.126 的部分双层、铺铜前副本。另见[独立工具](https://github.com/stelliakkk/easyeda-teardrops)及[特殊焊盘和图元 ID 复核](skills/easyeda-pcb/references/review-updates.md)。

<details>
<summary>更多规则入口与常用命令</summary>


按需查阅[布局](skills/easyeda-pcb/references/layout-rules.md)、[布线](skills/easyeda-pcb/references/routing-rules.md)、[地与铺铜](skills/easyeda-pcb/references/board/layout-ground-pour-rules.md)、[叠层与阻抗](skills/easyeda-pcb/references/stackup-and-impedance.md)、[模拟与接口](skills/easyeda-pcb/references/mcu-interfaces.md)和[射频与生产验收](skills/easyeda-pcb/references/si-rf-production.md)。

更多命令可在技能目录运行。每个入口都支持 --help。

```sh
python -B -X utf8 scripts/schem.py blocks
python -B -X utf8 scripts/rules.py width --current 2 --copper 1oz --delta-t 10 --length-mm 50 --json
python -B -X utf8 scripts/plan.py assets/plan.example.json --report
```

</details>

## 如何判断检查结果

check.py 接受[规范化 JSON](skills/easyeda-pcb/design.md)，不能直接把任意 EDA 工程文件或截图改名后传入。先从同一版本导出器件、真实焊盘、走线、过孔、实铺铜及挖空、机械孔、板框和开槽。使用真实单位、层序与覆盖声明。工程输出和备份保存在技能目录以外。

| --gate 退出码 | 判定 | 下一步 |
|---:|---|---|
| 1 | BLOCKED | 处理硬性错误，重新核对 |
| 2 | INCOMPLETE | 补数据、原生报告或人工复核证据 |
| 3 | REVIEW | 逐项评估警告并登记结论 |
| 0 | PASS | 已提供范围内的检查满足条件，仍由工程负责人决定是否生产 |

**局部 PASS、零 DRC 错误或完整的文件清单都不能单独证明可投板。** 工艺参数按实际订单复核。阻抗与热计算只供初估。绝缘需使用适用标准与已核定限值。复杂几何、独立 CAM 提网、仿真和实物测试需另行完成。

## 验证、隐私与许可

- 本地在 Windows 的嘉立创EDA专业版 4.1.126 做过原生 CLI 只读探测。CI 在 Windows、macOS、Linux 验证离线脚本和模拟通道。未在三种系统上验证真实编辑器写入或插件端到端操作。
- 从仓库根目录运行 `python tools/validate.py` 和 `python -m unittest discover -s skills/easyeda-pcb/tests -v`。无 Node.js 时跳过两项 JavaScript 模拟测试，未安装 Shapely 时跳过可选泪滴几何测试。
- 审板默认只读。写入前确认目标、授权和备份，避免双路并发写。请勿上传私人工程、未脱敏日志或会话标识。[安全与隐私](SECURITY.md)
- [MIT](LICENSE) · [上游项目与许可](THIRD_PARTY_NOTICES.md) · [设计资料与适用范围](skills/easyeda-pcb/references/sources.md) · [更新记录](CHANGELOG.md) · [反馈问题](https://github.com/stelliakkk/easyeda-pcb-skill/issues/new/choose)

本项目为社区维护的独立整合版，与嘉立创或 EasyEDA 官方没有隶属关系。
