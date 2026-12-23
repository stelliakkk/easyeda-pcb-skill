# 规则来源与复核记录

发布版 v2.1.0，整理日 2026-12-23。链接定位公开技术资料，IPC、IEC 的目录和摘要仅用于确认范围，不能用来宣称满足全文或认证。使用时记录项目版本、实际订货号及手册修订/章节、订单选项与日期、规则 ID、适用网络、限值与单位、测量/脚本、证据和获准例外。工程规则随同版工程保存，更新器件、叠层、固件复用、工艺或标准后复核关联项。

| 编号 | 适用来源 | 验证边界 |
|---|---|---|
| SCH、MCU | [TI 原理图审查](https://www.ti.com/lit/ug/spracu5e/spracu5e.pdf)、[S3 原理图](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html)、[C3](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c3/schematic-checklist.html)、[C6](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c6/schematic-checklist.html)、[RP2040](https://datasheets.raspberrypi.com/rp2040/hardware_design_with_rp2040.pdf)、[CP2102N](https://www.silabs.com/documents/public/data-sheets/cp2102n-datasheet.pdf) | 引脚类型与模板只查已声明域，启动/时序和后缀查原厂。 |
| CLK、MCU | ST 的 F1 AN2586、[F4 AN4488](https://www.st.com/resource/en/application_note/dm00115714.pdf)、[G4](https://www.st.com/resource/en/application_note/dm00442716-getting-started-with-stm32g4-series--hardware-development-boards-stmicroelectronics.pdf)、[晶振 AN2867](https://www.st.com/resource/en/application_note/cd00221665.pdf) | 起振、驱动与晶体参数实测。 |
| PWR-01、EMC | [TI 关断负载](https://www.ti.com/lit/an/slvae59a/slvae59a.pdf)、[ESD](https://www.ti.com/lit/an/slvaex9b/slvaex9b.pdf)、[TVS 选型](https://www.ti.com/lit/an/slvae37/slvae37.pdf)、[掉电保护](https://www.ti.com/lit/ab/scda015c/scda015c.pdf)、[Littelfuse 熔断器](https://www.littelfuse.com/assetdocs/fuseology-selection-guide?assetguid=d812dff2-1c47-4dc3-bce7-07a4001ddc32) | 二极管、耐压和钳位初筛，现场故障波形另验。 |
| PWR-02 | [Buck](https://www.ti.com/lit/an/slva477c/slva477c.pdf)、[Boost](https://www.ti.com/lit/an/snva731/snva731.pdf)、[四开关](https://www.ti.com/document-viewer/lit/html/SSZTAE5/GUID-1402DA8B-73DB-44B4-B203-A3AF307A6C45)、[LDO](https://www.ti.com/lit/ta/ssztac2/ssztac2.pdf)、[SY8089A1](https://datasheet.lcsc.com/lcsc/2001171834_Silergy-Corp-SY8089A1AAC_C479074.pdf) | 经验计算、反馈初筛，工作边界和补偿按具体 IC。 |
| TH、PDN | [IPC-2152 范围](https://www.ipc.org/TOC/IPC-2152.pdf)、[试验条件](https://www.ipc.org/system/files/technical_resource/E7%26S22_03.pdf)、[TI 热参数](https://www.ti.com/lit/an/spra953d/spra953d.pdf)、[ADI MT-101](https://www.analog.com/media/en/training-seminars/tutorials/MT-101.pdf)、[村田 MLCC](https://article.murata.com/en-eu/article/technical-report-technology-part-2) | 不具备热场和 PDN 求解能力。 |
| ISO | [IEC 60664-1:2020+AMD1:2025](https://webstore.iec.ch/en/publication/107319)、[TI 驱动绝缘案例](https://www.ti.com/lit/wp/slyy080b/slyy080b.pdf) | 只比较项目核定值，数值不跨产品复用。 |
| ANA | [混合信号接地](https://www.analog.com/en/resources/analog-dialogue/articles/2022/09/02/02/40/what-are-the-basic-guidelines-for-layout-design-of-mixed-signal-pcbs.html)、[SAR 建立](https://www.ti.com/lit/an/sbaa256b/sbaa256b.pdf)、[分流采样](https://www.ti.com/lit/an/slvaf66/slvaf66.pdf) | 精度预算、回流及瞬态需另验。 |
| BUS | [NXP UM10204](https://www.nxp.com/docs/en/user-guide/UM10204.pdf)、[TI RS-485](https://www.ti.com/lit/wp/slla545/slla545.pdf)、[SP3485](https://www.maxlinear.com/ds/sp3485.pdf)、[CAN](https://www.ti.com/lit/an/slla270/slla270.pdf)、[Type-C R2.0 历史基线](https://www.usb.org/sites/default/files/USB%20Type-C%20Spec%20R2.0%20-%20August%202019_0.pdf)、[TUSB320](https://www.ti.com/lit/ds/symlink/tusb320.pdf) | 当前协议版本、角色与整条总线配置单独确认。 |
| SI、RF | [TI SLLA414A](https://www.ti.com/lit/an/slla414a/slla414a.pdf)、[TUSB1310A §6.2.4.1](https://www.ti.com/lit/ds/symlink/tusb1310a.pdf)、[S3 布局](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html)、[板厂求解器](https://jlcpcb.com/pcb-impedance-calculator) | 需使用实际叠层和 PHY。 |
| DFM、DFT | [中国站工艺](https://www.jlc.com/portal/vtechnology.html)、[IPC-7351 范围](https://www.ipc.org/TOC/IPC-7351.pdf)、[QFN](https://www.ti.com/lit/an/slua271c/slua271c.pdf)、[贴装方向](https://jlcpcb.com/help/article/how-to-check-and-confirm-parts-placement-before-assembly)、[Gerber 2024.05](https://www.ucamco.com/files/downloads/file_en/456/gerber-layer-format-specification-revision-2024-05_en.pdf) | 孔、铜、边距为部分自动检查，工装、板厂审核与 CAM 另验。 |
| CU、GATE | [原理图规则](https://prodocs.lceda.cn/cn/schematic/design-design-rule/)、[PCB 规则](https://prodocs.lceda.cn/cn/pcb/design-design-rule/)、[DRC](https://prodocs.lceda.cn/cn/pcb/design-check-drc/) | 核实规则开关、区域优先级、豁免、分组和实际条数。 |

旧 TY、EM、ASUS、BELL 编号是历史企业参考和追踪标识。原件版本或当前适用性未核实时，只可用作经验筛查。脚本局部阈值不属于 IPC 强制值。

## 维护与升级

- 从旧版升级时，按 [工具契约](../design.md) 重新导出同版网表、快照和改线基线。保留原始导出，不替旧快照猜测覆盖项。局部筛查和整板门禁分别报告。旧五列线段缺宽度时须重建。初筛参数 placement.edge_clearance.body_screen_mil 只约束器件包围框。legacy_em_only 只保留历史铜边距。
- 规则调整记录版本、修改原因、出处、原值和新值、受影响网络或订单、正反例及结果。厂商数值在 jlc-profile.json 维护单独 revision。项目临时例外记录适用对象、理由、批准人、剩余风险、证据与失效条件，不修改全局默认值。
- 新规则按下表明确自动覆盖。每条新增数值写一个边界满足例和一个越界例，缺输入验证 UNKNOWN 或非零退出。运行入口所列测试，再在对应版本复核预期结果。只读检查与改板使用同一标准。

| 规则组 | 自动检查 | 还要人工判定的事项 |
|---|---|---|
| SCH | schem.py 和 electrical.py 检查已建模电路、引脚和额定条件。硬冲突 FAIL，缺映射 UNKNOWN | 真实封装与物料、未建模电路、瞬态和容差 |
| PWR、TH、ISO | rules.py 进行初算和限值比较。关键输入缺失时不作绝缘合格结论 | 产品条款、三维路径、实测温升与热场 |
| CU、DFM | connectivity.py 按已覆盖二维图元核对短开路和部分工艺。缺模型 UNKNOWN | 异形铜、特殊孔、完整板厂 DFM 和实铺回流 |
| RT、PL | check.py 和 journal.py 做位置、走线、变更筛查。候选切段需复核，证据不足不放行 | 真实装配、设计意图、豁免依据和改线归属 |
| SI、RF、EMC、DFT | 阻抗估算及文件清点，人工结论列入证据清单 | 仿真、仪器测试、独立 CAM 提网与装配验证 |
| GATE | evidence.py 核对版本、计数、文件与指纹。未解决告警 REVIEW，缺证 INCOMPLETE，硬错误 BLOCKED | 复核报告正文、同版性及是否获准投板 |
