# 配置与故障定位

从所安装的 easyeda-pcb 目录执行命令。参数的详细语义见 [连接手册](../skills/easyeda-pcb/references/connection.md)。

| 设置 | 默认 | 作用 |
|---|---|---|
| EASYEDA_CONNECTION_MODE | auto | auto、cli、plugin、both |
| EASYEDA_CLI_PATH | 自动查找 | 信任的原生 CLI 可执行文件绝对路径 |
| EASYEDA_ALLOW_PLUGIN | 未设置 | 设为 1 时允许 auto 在未发现 CLI 且未指定会话时尝试已启动的桥接 |

用进程环境变量配置本地程序，不要把个人路径提交到 Git。命令行显式选项优先。项目级约束如板厂、铜厚和网类写入工程配置与快照。逐网手工布线、保留现有走线、输出语言等偏好可以写进自己的工作区指令，仓库没有隐式加载私人配置或工程脚本。

## 原生 CLI

```powershell
$env:EASYEDA_CLI_PATH = 'D:\EDA\lceda-pro.exe'  # 改成自己的真实安装路径
python -B -X utf8 scripts/probe.py --via cli
```

```sh
EASYEDA_CLI_PATH=/opt/easyeda-pro/easyeda-pro python3 -B -X utf8 scripts/probe.py --via cli
```

程序路径和客户端连接分别判断。先打开工程和目标页，再做只读探测。多窗口时按实际会话 ID 指定 --session。客户端版本和发行渠道可能不同，先核对本机 --help、session list、doc api、invoke。不能把旧社区 easyeda 命令直接交给官方 CLI。

## 可选插件

1. 仅有实时交互需求时，参考 [EasyEDA 官方 API 项目](https://github.com/easyeda/easyeda-api-skill) 选择兼容的 Release。按该版说明安装 Node.js 及 run-api-gateway 扩展。无需把它的技能入口复制到本项目。
2. 在单独目录检查上游服务的来源、启动命令和依赖，再按其说明启动本地桥接。只绑定本机。公开版不携带服务端或客户端扩展。
3. 回到本技能目录，执行 `python -B -X utf8 scripts/probe.py --via plugin`。多窗口指定 --port 和 --window。希望对比两个通道时使用 --via both。
4. 若不再使用，按上游说明停用桥接并恢复 auto。技能不会自行安装或启动这些组件。

## 常见输出

| 状态 | 处理 |
|---|---|
| offline READY / cli not found | 可以使用离线工具。需要联机才检查安装、进程和 PATH。 |
| no-client / multiple-clients | 通过 --cli-path 指定可信绝对路径。 |
| no-match / select-session | 核对客户端运行状态、目标工程、会话 ID 与活动文档。 |
| no-bridge / select-window | 仅检查自己启用的桥接与窗口。只用 CLI 时不需要处理插件。 |
| different-documents / unverified | 暂停写入。比对项目和页面标识。空白工作区可能没有活动文档。 |
| 命令超时 | 先回读已落盘或已修改的内容，核实是否仍在执行。不要重放可能已成功的指令。 |
| INCOMPLETE / UNKNOWN | 查报告中缺失的字段和证据。不要复制样例的覆盖声明或生成假报告。 |

诊断中的工程名、路径、会话与文档标识应先脱敏。
