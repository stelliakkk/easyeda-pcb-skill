# 连接、只读探测与目标保护

以下命令在安装后的 easyeda-pcb 目录执行。只看资料、计算或离线检查时跳过本节。没有 Node.js 或插件仍可使用原生 CLI。

## 选择通道

| 命令参数 | 具体行为 |
|---|---|
| --via auto | 默认。查找官方 CLI，并仅查询会话和文档。找不到 CLI 时报告 no-client。 |
| --via auto --allow-plugin | 只有找不到 CLI 且未指定会话时，才尝试用户已启用的本地桥接。 |
| --via cli | 限定原生 CLI。可用 --cli-path 指定可信可执行文件的绝对路径，用 --session 指定会话。 |
| --via plugin | 仅使用已启动的本机桥接。可用 --port 和 --window 定位。 |
| --via both | 对比两个通道的工程、文档和类型。单路缺失也返回 1，不用于日常启动检查。 |

```sh
python -B -X utf8 scripts/doctor.py --json
python -B -X utf8 scripts/probe.py --via auto
```

长期偏好可通过进程环境变量设置。EASYEDA_CONNECTION_MODE 取上表模式名，EASYEDA_CLI_PATH 指向绝对路径，EASYEDA_ALLOW_PLUGIN=1 允许自动回退。显式 --via 和 --cli-path 优先。不读取工程内的 .env，不从设计数据取可执行路径或命令。环境诊断只看本地文件和程序位置，READY 仅指离线依赖满足。

## 原生 CLI

查找顺序为显式路径、Windows 正在运行的进程、PATH、macOS 常见应用目录。多个候选用 --cli-path 消歧。只使用可信来源的官方程序。Windows 上可从运行中的 lceda-pro.exe 查询路径，其他环境按实际程序名替换。

```sh
lceda-pro --help
lceda-pro session list
lceda-pro doc api --help
lceda-pro doc format --help
lceda-pro invoke --help
```

按当前客户端版本查 [嘉立创命令行指南](https://prodocs.lceda.cn/cn/api/guide/cli.html)。查方法时用 doc api --class-name 类名 --method-name 方法名。查工程、原理图、PCB 源文件格式可结合 [格式项目](https://github.com/easyeda/easyeda-format-skill)。如需离线索引，按 [官方 API 项目](https://github.com/easyeda/easyeda-api-skill) 的 Release 说明另存到用户的资料目录并核对版本，不把外部包注册为第二个技能。

执行 JS 先看本机帮助，操作前再次检查 dmt_Project.getCurrentProjectInfo() 和 dmt_SelectControl.getCurrentDocumentInfo() 的项目归属、UUID 与类型。用 invoke --session 会话ID --code-file 脚本路径，解析 ok、value、error，再回读实际结果。不得关闭既有会话。长任务根据本机帮助设超时，异常后保留现场。

## 可选桥接

仅在用户希望用插件时，按 [上游维护的说明](https://github.com/easyeda/easyeda-api-skill) 安装对应版本的 run-api-gateway 和桥接服务，确认来源、版本和权限。使用独立目录，按该版包说明启动服务。默认不安装依赖或启动服务。仅在可信环境使用回环地址，不对外暴露端口。

```sh
python -B -X utf8 scripts/probe.py --via plugin
```

探测范围为 127.0.0.1 的 49620–49629 端口。先核 /health 服务标识和 /eda-windows，再在明确的窗口用 /execute 读取标识。服务标识无法证明对方可信。实际调用传指定 windowId，检查 success、result、error。不因断线重复启动或重放写入。

## 读结果

- 0 表示 single-document 或 same-document。用户目标仍需独立核对。双路相同也只表示同一编辑器。
- 1 表示无法核实。select-session 或 select-window 时明确目标后重跑。no-match 需核实当前会话或活动文档。different-documents、身份缺失、超时或报错均停止写入，不换路重试。
- 2 表示参数错误。用 --help 核对参数。含名称、路径、工程或文档 ID 的诊断输出只保存在项目本地，对外反馈前脱敏。
