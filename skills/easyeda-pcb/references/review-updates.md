# v2.2.0 审板补充

## 客户端切换

切换版本或发现签名差异时运行 `python -X utf8 scripts/capabilities.py`。可用 --cli 指定受信任的绝对路径，或设 EASYEDA_CLI_PATH。脚本仅读取本机 CLI 文档，Windows 尝试读取文件版本。检查 DRC、飞线、源记录、Gerber 导出、文档就绪 5 个接口的调用参数前缀和返回类型特征。DOC_MATCH 表示文档符合已测调用形式。REVIEW 或 UNKNOWN 退出 2，先查本版重载、参数和返回值，缺少运行时验证仍需在隔离副本验证。4.1.126 中 DRC 文档可能只展示布尔重载，详细模式的实际结果是分组树。

## 走线创建到回读

每批操作保留请求坐标、线宽和返回 ID。目标不变且完成回读后先跑

```sh
python -X utf8 scripts/idmatch.py created.json readback.json
```

两份输入为走线数组，前者仅含本批创建请求及返回 ID，后者用完整同一 PCB 的当前导出。每条例如 `{"id":"t1","net":"VIN","layer":1,"x1":10,"y1":20,"x2":90,"y2":20,"width":10}`。沿用 journal 的 0.001 mil 归一化，端点可反向，必须同层同网等宽、唯一匹配。SAME 表示一致，REMAP 时保存映射并用实际 ID 记账。空输入、缺 ID、重叠多解、改宽、改层或切段均须核对。未解决时退出非零，禁止猜 ID 删除。不要把所有回读段都登记成本轮新增。

journal.py verify 自动报告唯一的基线 ID 漂移 RT-JRN-REMAP，保留原账。声明删除、同 ID 改形、丢失新增、原生分段仍独立检查。映射只提供几何对应关系，不证明操作来源。

## 布局与连通性

- 对 components 中的 C 器件可写入 `"capacitor_role":"bulk"`。按原理图与器件用途指定 bulk 储能、decoupling 去耦、dual 两用、timing 定时、filter 滤波或 other。bulk、timing、filter、other 不计作近端去耦。未标注时保留网络初筛，PDN-ROLE 提醒复核。无效标签标为 UNKNOWN。不要单凭容值分类，PDN-PIN 仍从芯片脚核对同供电和返回域。距离不能证明回路电感合格。
- 矩形镀通焊盘示例为 `{"number":"1","shape":"rect","x":150,"y":200,"w":80,"h":60,"rotation":90,"net":"VIN","plated":true,"layers":[1,2],"hole":30,"hole_type":"round"}`。hole 标量表示居中圆孔直径，单位 mil，孔环按短边核算。导入器须保留真实铜层序列、孔型和偏移。槽、非等形叠层及偏心孔不可简化成居中圆孔，应报告未覆盖。
- 同网同层的精确节点按出线方向识别正交 T 形 RT-JUNCTION、四向 RT-CROSS 和贴片焊盘中心 RT-PAD-EXIT。均为 INFO，复核分支意图、回流和焊盘外铜形。普通 L 角、锐角、异层和近而不重合的端点不使用此豁免。未切段的线中点需另查。
- [原生泪滴副本与铜层复核](teardrops.md)为独立可选步骤。常规 gerber_check.py 负责文件清单，tearcheck.py 只核约定格式的泪滴区域与前后指令。
