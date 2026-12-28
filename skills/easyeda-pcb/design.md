# easyeda-pcb 工具契约

命令以本技能目录为基准，Python 3.10+ 标准库，建议加 -B -X utf8。示例中的相对工程文件应替换为工程输出目录中的绝对路径。校验时用原始文件字节计算 SHA-256，避免管道改变编码。只有经授权的 EDA 操作可以改工程。CLI 适配、重试及只读边界见 [入口](SKILL.md)。

## 原理图

按 [工作流](references/schematic-workflow.md) 核对需求与料号。全部子命令可查 --help。

```text
python scripts/schem.py spec --help
python scripts/schem.py blocks
python scripts/schem.py chips
python scripts/schem.py netlist spec.json -o nl.json --report
python scripts/schem.py erc nl.json --json --strict
python scripts/schem.py bind nl.json pins.json -o bound.json
python scripts/schem.py bom bound.json --help
python scripts/schem.py playbook bound.json --project-uuid 实际工程UUID --page-uuid 实际页面UUID --js draft.js
```

- [规格示例](examples/spec.example.json) 展示结构，不能直接投板。顶层 revision 绑定设计版本。rails 记录 name、v、min_v、max_v、i_a、from，blocks 记录 type、instance、count、params。重复实例要保证位号、局部网、独立端口和电源域没有意外共用。多实例默认给 UART、CAN、RS485 和 USB 的部分网络加序号，跨块共享总线逐网确认。见 [模板](references/circuit-blocks.md)。
- Buck/LDO 明确 vin_net、rail、vout、iout。--chip power_buck=sy8089 只为适用器件生成理论反馈候选，r_top、r_bottom 是实选阻值，tolerance 为输出相对误差初筛（默认 0.01）。核实真料、输入范围、电感、频率、电容、温升和瞬态。RS485/CAN 的 term 用布尔值指定本地终端，bias 仅在需要的位置启用，rt_equivalent 为整线等效 Ω，idle_min 为要求的空闲差压 V。
- [最小网表](examples/v2.netlist.json) 包含 parts、nets 两套对应关系。parts 的 ref、kind、value、pins 必填。pins 将逻辑引脚映到网络，pin_no 映到实际焊盘号，单脚可用非空字符串或整数，多个同网脚用非空编号数组。提供映射时需覆盖全部逻辑脚，同一物理脚不得跨网。nets 的 pins 为“位号.逻辑脚”数组；class 可取 signal、power、ground。禁止把跨页同名、同名多脚及多单元隐脚静默合并。
- IC/MCU 的 pin_types 逐脚指定 input、output、open_drain、power_in、power_out、tristate、bidirectional 或 passive。明确禁止连接的脚不加入已接网络，nc/dnc 出现在已接引脚上会报错。pin_limits 按引脚填写 voh_min、vol_max、vmax 或 vih_min、vil_max、abs_max（V）。仅对给出的界限做比较。clock_source 可指定 internal。无源受电母座 cc_mode=passive_sink，其他角色需按 BUS-01 核实。脚本不会推导完整芯片模型。
- bind 输入按位号记录 pins 数组（n、name）。重名冲突、缺失、部分映射及 EP 必须核对实物，保留 bind_status。生成 JS 仅用于已授权的目标空白原理图页草稿。先核本机 API、唯一料号、引脚映射和电气条件。执行时强制匹配活动页类型 1、parentProjectUuid 和 uuid，无法核对即停，不自动选页或保存。异常可能已局部落笔，先导出差异，勿重放。落笔后查实物绑定、短线误连、图面和原生规则。

## 设计初算

```text
python scripts/rules.py width --current 2 --copper 0.5oz --delta-t 5 --layer inner --length-mm 25 --temp-c 60 --json
python scripts/rules.py via --thickness 1.6 --drill 32
python scripts/rules.py impedance --type diff-microstrip --w 0.15 --h 0.12 --s 0.16 --er 4.2 --t 0.035
python scripts/schem.py calc ldo --vin 5 --vout 3.3 --iout 0.2 --iq 0.001 --dropout 0.4 --theta-ja 65 --ambient 50
python scripts/schem.py calc rs485-bias --vcc 3.3 --rt 120 --terminators 2 --threshold 0.2 --margin 0.05
python scripts/schem.py calc i2c --mode fast --cb-pf 150 --vcc 3.3 --vol 0.4 --iol-ma 3
```

- width 用名义铜厚和 IPC-2221 经验式初估。可传 --width-mm 计算指定截面压降。局部颈缩、脉冲、过孔、散热与温升另按 [TH-01](references/power-safety.md) 核算。via 的孔径和候选尺寸用 mil。layers 和 spacing 是历史建议，订单能力见 [工艺档](assets/jlc-profile.json)。阻抗用 mm，差分边距 s 必填，参考面定义见 [叠层](references/stackup-and-impedance.md)。
- clearance 停用旧表。输入工作电压 --voltage 及 --standard、--insulation、--pollution、--material、--category、--altitude-m、--impulse-v、--frequency-hz、--required-gap、--required-creep、--gap、--creep。距离用 mm。缺项 UNKNOWN，低于核定值 FAIL，MEETS_INPUT_ONLY 仅表示两条数值比较满足。旧 side/input-range 参数不用于选表。
- LDO 电流单位 A，dropout 单位 V，theta-ja 单位 ℃/W。RS485 的 rt 为单只终端电阻。晶体、LED、继电器、TVS、Buck、RC、ADC 的默认计算仅用于估算，按 [专项清单](references/mcu-interfaces.md) 复核。

## PCB 数据和账本

先查 [布局计划](references/layout-plan.md)。以同版实际导出构建 [快照示例](examples/v2.snapshot.json)，禁止复制示例覆盖声明。

```text
python scripts/plan.py assets/plan.example.json --report
python scripts/journal.py baseline --lines pre.json --objects pre-objects.json -o journal.json
python scripts/journal.py record --journal journal.json --net VDD --delete 101 --add 301,302,303
python scripts/snap.py --components comps.json --lines lines.json --vias vias.json --outline outline.json --extra extra.json --copper 2 --thickness 1.6 -o snapshot.json
python scripts/check.py snapshot.json --netlist nl.json --gate --journal journal.json --evidence evidence.json --json
```

1. 在全部数据源统一坐标方向与原点。平面 mil，板厚和高度 mm。outline 为 points 轮廓和可选 cutouts 数组，每条环由有序 [x,y] 点构成。器件 x/y 为实际轴对齐外包框中心，w/h 为旋转后包围框，另保留 rotation、layer、height_mm、courtyard。脚本仅做本体矩形初筛，真实 courtyard、限高、插拔和装配干涉需独立复核。
2. pads 提供 number、net、x/y、layer、shape，circle 给 diameter，rect/oval 给局部 w/h 和板坐标绝对角度（度），polygon 给绝对 points 和可选 voids。跨层圆焊盘给 plated=true、hole 及完整 layers。过孔给 id、net、x/y、hole、diameter、连续 layers，按实际铜层编号从顶到底列出。线段给 id、net、x1/y1/x2/y2、layer、width，限圆端。无走线须核实后 --allow-empty。
3. extra.json 包含 revision、board、coverage、pours、holes 及可选的 diff_pairs（每项两个网名）、fiducials、arcs、unmodeled 和 object_changes。board 包括 units=mil、layer_ids（实际从顶到底）、clearance_mil、min_width_mil、edge_mil 或已支持的成型工艺、fiducials_required。圆形机械孔 holes 给 x、y、hole（成品直径）、plated 和 copper_keepout_mil（从孔中心算的禁铜半径）。keepout_mil 仅用于器件避让。板内铣槽用实轮廓 cutouts，未转换的异形孔另列 unmodeled。net_clearance_mil 是网名到额外最小间距的映射。采用国内常规刚性板工艺时才设置 fab=JLC-CN、copper_oz 和 edge_finish=routed 或 vcut，混合工艺、差异铜厚与局部特例单独复核。
4. pours 每个连续实铜区域一项，给 id、net、layer、points、voids（内孔环列表）。只用重铺后有效几何。coverage 的 pads、traces、vias、outline、arcs、pours、holes 逐项与源图元总数对账后才标 true，确认无对象才可给空数组。弧、特殊孔、异形焊盘、未转换图元保留在 arcs 或 unmodeled，禁止用包围框代替实际铜。检查采用二维圆端线段、圆环、旋转矩形、长圆和简单多边形的边距及同网连通分组。复杂布尔运算、净表桥接、回流质量和隔离沿面路径须独立验证。
5. journal 以同网图元 ID、位置、层、宽度核对，确认空板可加 --empty-board。仅完整覆盖、同层同宽的切段候选可初步豁免，人工复核覆盖。--objects 用归一化快照的 vias 与 pours 数组，changes.json 以及最终快照 object_changes 用“vias:ID”或“pours:ID”到变更理由的映射。确实未改这两类时可省略对象基线并在快照声明 objects_changed=false。只读无改线省略 --journal。

仅独立追查账本差异时用 `journal.py verify`。高速板按[高速模块](references/high-speed.md)在 extra 中声明 high_speed、requires_high_speed 和对应 diff_pairs。--hs-only 只算声明路径，不与 --gate 混用。

--brief 只压缩控制台，--report 路径保留完整 JSON。中间检查可加 --reuse，依据快照、网表、账本、检查模式、解释器、脚本和规则文件内容复用同一份可信本地报告，连同 FAIL 和 UNKNOWN 原样返回。仅适用于离线文件，不会检查编辑器是否另有变动。更新快照后再判断复用。--gate 永远重新计算并核对证据，不接受 --reuse。不同阶段和板卡版本分开保存报告。

## 制造与验收

`python scripts/gerber_check.py manifest.json` 只核文件清单、大小、指纹与部分格式标志。manifest 给 revision、copper_layers、assembly 和 files 对象。键为 copper_1 到 copper_N、mask_top、mask_bottom、outline、drill、netlist，装配再给 bom、cpl、paste_top。补列实际的 drill_npth、silk_top、paste_bottom 等。值为相对清单的文件路径。INVENTORY_OK 后仍按 [DFT-01](references/si-rf-production.md) 用独立 CAM 提取实际铜网并交叉检查。

整板清单 evidence.json 给 revision、snapshot_sha256、netlist_sha256、routing_changed，传账本再给 journal_sha256。checks 按下表逐键填报告。每项给 status（PASS、REVIEW 或 FAIL）、reviewer、file、sha256、unresolved_warnings。相对路径以清单目录为准。仅 assembly 可在不适用时填 NA 和 reason。哈希用小写十六进制。不要虚构外部结果。

| 键 | 所需核验 |
|---|---|
| native_erc、native_drc、unrouted | 原生原理图、PCB 和未布线，各给 errors 实际条数。原生 ERC 和 DRC 必须明确给出未处理警告的非负整数计数 |
| copper、schematic_pcb | 铺铜回流、原理图至 PCB 的逐脚核对 |
| electrical、mechanical、silk_mask | 电气专项、机械配合、丝印阻焊钢网 |
| high_speed | 有高速声明或差分对时另需高速约束、阻抗、时序与参考铜复核证据 |
| dfm、cam_netlist、assembly | 板厂 DFM、独立制造数据逐网核对、装配文件 |

--gate 的退出码按优先级为 1 BLOCKED（FAIL）、2 INCOMPLETE（UNKNOWN）、3 REVIEW（WARN）、0 PASS。摘要已合并 ERC，不能重复计数。命令失败先看错误和退出码。无 --gate 仅局部初筛。文件哈希只确认字节一致，不能证明报告内容正确。证据清单不能消除脚本中的未知项。实际不支持项需在报告中独立给出人工判定与证据。PASS 不代表可直接下单。
