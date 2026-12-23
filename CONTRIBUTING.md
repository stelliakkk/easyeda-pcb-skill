# 参与改进

在仓库根目录运行下列命令。验证只需 Python 3.10+，Node.js 用于两项模拟编辑器测试。

```sh
python -B -X utf8 tools/validate.py
python -B -X utf8 -m unittest discover -s skills/easyeda-pcb/tests -v
```

规则修改请给出适用型号、工艺或标准修订、单位与来源链接，附正常、越界和缺输入的最小可公开样例。说明哪些检查能自动执行，哪些需要仪器或人工。新增测试使用临时目录或合成数据，不访问真实客户端、端口或在线账号。

保持唯一 SKILL.md，新增资料从入口或已有参考页引导。新增文件加入 Git 后可运行 `python tools/validate.py --package` 检查安装包。禁止提交私人板卡、诊断原始输出、凭据、未授权的手册和第三方二进制包。
