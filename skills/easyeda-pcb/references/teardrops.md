# 在副本上生成和验证原生泪滴

只在用户明确要求时使用。先确认工程、PCB UUID、版本、授权阶段，保留原件和完整基线。实验工具只写新文件，不操作当前窗口，不代替原生 DRC、回流路径检查或投板验收。

## 操作顺序

使用 Python 3.10+，生成几何需在选定虚拟环境安装 `python -m pip install "shapely>=2,<3"`。其余检查和撤回只用标准库。以下命令从含 scripts 的目录执行。将文件名、网络、间距和输出目录换成已核实的值，输出位置须在活动工程树外。

```sh
python -X utf8 scripts/teardrops.py INPUT.epro2 --clearance 10
python -X utf8 scripts/teardrops.py INPUT.epro2 --net VIN --net VOUT --clearance 10 --rectangular
python -X utf8 scripts/teardrops.py INPUT.epro2 --net VIN --net VOUT --clearance 10 --rectangular --out NEW.epro2
python -X utf8 scripts/teardrops.py NEW.epro2 --undo NEW.epro2.tears.json --out RESTORED.epro2
```

1. 默认只预览。先从原生编辑器读出同一版的 DRC 明细、完整飞线、焊盘、过孔、走线及铜层 Gerber。已存在连接错误时先解决或暂停对应网络。未铺铜的地网可能有大量飞线，明确选取已验证的网络，不按网络名字猜测连接状态。
2. 逐网用 `--net`，命令行写入要求显式选择网络或 `--all-nets`。只有在检查过所有候选网络后才用全网选项。任一指定网络无可用候选时停止写入。多个已布线 PCB 用 `--board PCB_UUID` 选定，撤回也需指定。预览和写入的选项须一致。几何互斥时先匹配的候选保留，改变筛选或启用矩形可能改变其他候选。
3. 生成独立文件和 `.tears.json`。两者均含工程信息，保存在本地项目目录，禁止公开。保留未打开的副本用于撤回，在另一份副本上做编辑器试验。撤回只针对本工具生成且散列与清单相符的文件，写出第三份文件。重新保存、压缩或修改后失配即停止，勿修改清单强行撤回。ZIP 复原比对成员路径和解压内容，外层压缩字节或时间戳可不同。

## 几何适用范围

| 项目 | 支持与限制 |
| --- | --- |
| 输入 | 未加密 V3 .epro2，或含所需封装记录的 .epcb2。本地文件最多 96 MiB，压缩包最多 4096 个成员，展开合计最多 128 MiB。不要处理来源不明的文件。 |
| 默认目标 | 普通过孔、圆形镀通孔焊盘，单条同网直线从中心引出。生成闭合折线采样轮廓和 TEARDROP 线端关联。 |
| 可选目标 | `--rectangular` 增加直角矩形贴片和居中圆孔矩形镀通焊盘。只考虑沿局部轴线正交出线，跳过斜出线。 |
| 障碍与退让 | 双层板单个闭合板框，支持直边和单段不超过 180° 的圆弧，弦误差上限 0.02 mil。轴对齐矩形禁布区、部分封装圆孔和槽孔按保守包围区域避让。槽不作为目标。少量支持的水平铜字按整条带避让，未计算真实字形。 |
| 不生成 | 多线共端点、锁定、宽短线、相邻铜冲突、边缘空间不足、T 结、变宽过渡。遇到活动内层、已有铺铜及残留 POURED、有效泪滴、部分自定义焊盘、未支持铜图或板框时整板停止。不要为通过检查自动删铜或移除约束。 |
| 规则 | 单位 mil。间距默认且至少 8，板边至少 20，均需按项目更严的要求复核。未自动继承网络类、板厂、安规、阻焊开窗和热焊盘约束。 |

## 原生编辑器回读

- 在新目录对同版基线与输出的 .epcb2 执行 `lceda-pro format validate --file FILE.epcb2`。压缩包需先准备对应 PCB 与依赖。查看内层 summary、错误类型、字段和位置。外层调用成功不能代表格式无错。已有 PRIMITIVE.display 和 PREFERENCE.preferenceConfig 缺失应分别记录，不自动补值或全局忽略。
- 单通道逐份打开隔离试验工程，验证工程身份、PCB UUID 和父工程。检查网络、走线、焊盘、过孔、层、板框和铜区。用 sys_FileManager.getDocumentSource 读有效 TEARDROP，逐个核对 ID、refs、网络、层及轮廓。排除 PRIMITIVE 显示设置和空载荷删除记录。4.1.126 的区域查询可能报“单多边形验证不通过”，不据此判定泪滴不存在。
- 原生 `pcb_Drc.check(true,false,true)` 返回分组树，按叶节点统计并逐项核对对象。对 `pcb_Document.getRatlines` 分页取完，逐网比较端点。同组错误数或飞线总数相同仍可能发生对象变化。验证保存重开、修改关联线、移除时仅操作授权的实验副本。源文件清单撤回与编辑器菜单删除分开报告。

## 制造文件复核

```sh
python -X utf8 scripts/tearcheck.py NEW.epro2.tears.json after.zip --before before.zip
python -X utf8 scripts/tearcheck.py NEW.epro2.tears.json after.zip --before before.zip --native base.json new.json
```

核对 EasyEDA Pro 原始导出包内 Gerber_TopLayer.GTL 和 Gerber_BottomLayer.GBL，限公制绝对 4.5、无变换、TearDrop 分段、显式 G01 闭合区域。按层、点数、顶点次序双向循环匹配，每点容差 3 个坐标单位（0.00003 mm）。基线必须没有泪滴，比较其余指令时去除注释并按光圈定义归一化 G54 选用号。省略 --before 只核泪滴，不能据此声称其他铜未改。未覆盖所有 Gerber 方言、钻孔、网表、电气连接或完整 CAM。

--native 两份 JSON 分别含原始详细 `drc` 和完整 `rat`，例如 `{"drc":[],"rat":{"items":[],"hasMore":false,"total":0}}`。仅使用真实回读，不手填通过结果。退出 0 表示所选检查通过，1 表示原生明细或飞线非零，2 表示轮廓、指令或数据异常。程序只统计原生明细，仍需人工逐项比对和独立 DFM。现有通用铜几何检查未建模泪滴时标为未覆盖。

参考本地 `lceda-pro doc format --class-name TPcbTeardrop`、[官方文件夹工程说明](https://github.com/easyeda/easyeda-eprj3-format)和[泪滴菜单说明](https://prodocs.lceda.cn/cn/pcb/tools-teardrop/index.html)。命令行文档、文件记录和菜单操作分别验证。
