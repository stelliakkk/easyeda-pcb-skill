# 安装、更新与卸载

本仓库只有一个技能目录 `skills/easyeda-pcb`。Python 3.10 以上，使用标准库。Windows 如果没有 python 命令，可用 py -3。macOS 和 Linux 可用 python3。

## 方式一 · 下载技能包

1. 在 [Releases](https://github.com/stelliakkk/easyeda-pcb-skill/releases) 下载 easyeda-pcb.zip 与 SHA256SUMS.txt。Windows 用 Get-FileHash ./easyeda-pcb.zip -Algorithm SHA256，Linux 用 sha256sum，macOS 用 shasum -a 256 核对下载完整性。
2. 解压到临时目录。将里面的整个 easyeda-pcb 文件夹复制到目标技能目录。许可证、脚本、示例和参考资料放在一起。
3. 以 Codex 项目安装为例，最终路径应为 `项目根/.agents/skills/easyeda-pcb/SKILL.md`。确保没有多套一层同名文件夹。个人范围可安装到 `~/.agents/skills/easyeda-pcb`。两种范围选一种。其他宿主按各自 Agent Skills 路径安装。
4. 重开会话，检查技能列表是否出现 easyeda-pcb。若宿主未自动加载，可明确使用 $easyeda-pcb。浏览器聊天本身无法访问本地 EDA，宿主需具备本地文件与命令行能力。

## 方式二 · 源码安装

在目标项目根目录执行。若已存在同名安装，先按下文更新。

### Windows PowerShell

```powershell
$ErrorActionPreference = 'Stop'
$dest = Join-Path $PWD '.agents/skills/easyeda-pcb'
if (Test-Path -LiteralPath $dest) { throw '已有同名技能，请先备份' }
$tmp = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
git clone --depth 1 https://github.com/stelliakkk/easyeda-pcb-skill.git $tmp
if ($LASTEXITCODE -ne 0) { throw '下载失败' }
New-Item -ItemType Directory -Force -Path (Split-Path $dest) | Out-Null
Copy-Item -LiteralPath (Join-Path $tmp 'skills/easyeda-pcb') -Destination $dest -Recurse
python -B -X utf8 "$dest/scripts/doctor.py"
```

### macOS / Linux

```sh
(
  set -eu
  dest=.agents/skills/easyeda-pcb
  if [ -e "$dest" ]; then echo "Already installed"; exit 1; fi
  tmp=$(mktemp -d)
  git clone --depth 1 https://github.com/stelliakkk/easyeda-pcb-skill.git "$tmp"
  mkdir -p .agents/skills
  cp -R "$tmp/skills/easyeda-pcb" "$dest"
  python3 -B -X utf8 "$dest/scripts/doctor.py"
)
```

## 更新与卸载

将已有技能整体备份到宿主不会扫描的目录。保存自己的规则差异，核对 [变更记录](../CHANGELOG.md)，再用新目录替换旧版，避免新旧脚本混用。重开会话并运行离线样例。卸载时仅移走安装的 easyeda-pcb 文件夹。工程、输出和私人设置始终独立保存。
