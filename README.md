# EasyEDA PCB Skill

**在嘉立创EDA专业版中辅助设计原理图、布局布线和审板。** 一个统一的 `$easyeda-pcb` 技能。已有网表或快照就能离线检查，操作编辑器时优先使用原生 CLI。**无需安装额外插件。**

[![Tests](https://github.com/stelliakkk/easyeda-pcb-skill/actions/workflows/tests.yml/badge.svg)](https://github.com/stelliakkk/easyeda-pcb-skill/actions/workflows/tests.yml)
[![MIT](https://img.shields.io/badge/license-MIT-21866a)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)](https://www.python.org/)

[English](README_EN.md) · [下载技能包](https://github.com/stelliakkk/easyeda-pcb-skill/releases/latest) · [安装](docs/installation.md) · [连接与排障](docs/configuration.md) · [工具手册](skills/easyeda-pcb/design.md) · [贡献](CONTRIBUTING.md)

## 先看它能发现什么

下面两份新建的教学快照使用同一张网表，唯一变化是右图的 T3 缩短了 90 mil。两侧仍叫 LED_A，但走线末端与 LED 阳极之间隔着 62 mil。检查器会报告 **CU-OPEN**，定位到 R1.2 和 D1.2。

![5 V LED 教学电路的连通与开路对照，右图圈出缺失的铜](showcase/indicator.svg)

[查看原理图、BOM、坐标计算和可复现的对照实验](showcase/README.md)

## v2.2.0 新增

- [原生泪滴副本工具](skills/easyeda-pcb/references/teardrops.md)支持按网络预览、生成和撤回。可从导出的 Gerber 独立复核顶底铜轮廓。也可使用[独立仓库和合成样例](https://github.com/stelliakkk/easyeda-teardrops)。
- [审板补充](skills/easyeda-pcb/references/review-updates.md)说明矩形镀通孔、正交分支、电容用途、走线 ID 对账和 CLI 文档探测。
- 生成泪滴需可选的 Shapely 2.x。已验证的范围限专业版 4.1.126 部分双层、铺铜前副本，其他版本须另行复核。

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

## 能力与入口

| 任务 | 指引和工具 |
|---|---|
| 原理图与器件 | [15 种电路块](skills/easyeda-pcb/references/circuit-blocks.md)、[5 种具体实例](skills/easyeda-pcb/references/chip-variants.md)、[ERC 规则](skills/easyeda-pcb/references/schematic-rules.md)。schem.py / electrical.py 处理网表、BOM 和脚号核验 |
| 电源与信号 | [电源、热和绝缘](skills/easyeda-pcb/references/power-safety.md)、[MCU、模拟与总线](skills/easyeda-pcb/references/mcu-interfaces.md)、[阻抗](skills/easyeda-pcb/references/stackup-and-impedance.md)。rules.py 供初算和核定限值比较 |
| PCB 设计 | [布局](skills/easyeda-pcb/references/layout-rules.md)、[布线](skills/easyeda-pcb/references/routing-rules.md)、[铺铜](skills/easyeda-pcb/references/board/layout-ground-pour-rules.md)。plan.py 给出候选位置，journal.py 核对改线 |
| 审板 | snap.py 整理同版数据。check.py / connectivity.py 检查支持的二维铜形状、短路、断路、孔与板边、焊盘映射及走线异常 |
| 制造与交付 | [DFM](skills/easyeda-pcb/references/dfm-assembly-rules.md)、[SI、RF、EMC 与 DFT](skills/easyeda-pcb/references/si-rf-production.md)。gerber_check.py 清点生产文件，evidence.py 核对证据登记与文件指纹 |

更多命令可在技能目录运行。每个入口都支持 --help。

```sh
python -B -X utf8 scripts/schem.py blocks
python -B -X utf8 scripts/rules.py width --current 2 --copper 1oz --delta-t 10 --length-mm 50 --json
python -B -X utf8 scripts/plan.py assets/plan.example.json --report
```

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
- 从仓库根目录运行 `python tools/validate.py` 和 `python -m unittest discover -s skills/easyeda-pcb/tests -v`。无 Node.js 时跳过两项 JavaScript 模拟测试。
- 审板默认只读。写入前确认目标、授权和备份，避免双路并发写。请勿上传私人工程、未脱敏日志或会话标识。[安全与隐私](SECURITY.md)
- [MIT](LICENSE) · [上游项目与许可](THIRD_PARTY_NOTICES.md) · [设计资料与适用范围](skills/easyeda-pcb/references/sources.md) · [更新记录](CHANGELOG.md) · [反馈问题](https://github.com/stelliakkk/easyeda-pcb-skill/issues/new/choose)

本项目为社区维护的独立整合版，与嘉立创或 EasyEDA 官方没有隶属关系。
