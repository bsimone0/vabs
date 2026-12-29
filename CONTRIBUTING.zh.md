# 为 V.A.B.S 做贡献

**语言：** [English](CONTRIBUTING.md) · [Italiano](CONTRIBUTING.it.md) · 中文 · [हिन्दी](CONTRIBUTING.hi.md) · [Español](CONTRIBUTING.es.md) · [العربية](CONTRIBUTING.ar.md)

*由 AI 翻译，未经母语者审阅；如有出入，以意大利语版本为准。*

谢谢！每项贡献都按项目许可证（GPL-3.0-or-later）分发：提交更改即表示你
同意它以该许可证发布。

## 项目规则

1. **必须始终可以免费使用。** 不得要求任何付费 API、库或服务。`vabs/providers.py` 中的提供商必须有记录在案的
   免费套餐（`free_evidence`）；`vabs/freeguard.py` 会搁置其余的。只有当用户自己连接并允许花费时才使用付费密钥和订阅
   （`vabs/collegamenti.py`、`vabs/chatgpt.py`）：默认关闭，有上限，访客绝不使用，也绝不由模型决定。
2. **安全第一。** 不向模型发送任何机密（始终经过过滤器），不添加绕过
   `vabs/safety.py` 或 `vabs/sandbox.py` 沙箱的新命令，密钥只放在 `.env` 中。如果更改涉及这些文件，请在
   请求中说明对安全的影响。
3. **完整的代码。** 不留 TODO，也不留写了一半的函数。
4. **每项更改都有测试**，放在 `tests/` 中（`tests/test_<nome>.py`，用 `python -m tests.test_<nome>` 运行；`<nome>` = 名称）。
   测试不使用网络：`tests/stubs.py` 模拟 openai/httpx。没有你的更改时，测试必须失败。
5. **语言**：新消息在代码中用意大利语书写，简短清楚，其英文放在 `vabs/i18n_en.py` 中（相同的占位符 `{0}`；`vabs/i18n.py`
   在显示处翻译；`tests/test_fix124.py` 检查目录）。应用的文字还要放入 `vabs/i18n_web.py` 和 `vabs/i18n_world.py`。完整文档有
   英语和意大利语版本：修改一个文档时，另一种语言也要修改（术语表见
   [docs/GLOSSARY.md](docs/GLOSSARY.md)）。issue 和 pull request 可以用英语或意大利语书写。
6. **在哪里讨论**：问题和想法请到 [Discussions](https://github.com/bsimone0/vabs/discussions)；错误和
   需求请使用 issue 表单。

## 开发环境

```bash
./setup.sh
source .venv/bin/activate
for t in tests/test_*.py; do python -m tests.$(basename "$t" .py) < /dev/null | tail -1; done
./vabs.sh --checks      # 完整性检查（与每次启动时相同）
./vabs.sh --diagnostica    # 整体状况，不使用模型
```

`--checks` 运行完整性检查（与每次启动时相同）；`--diagnostica` 检查整体状况，
不使用模型。

在内存较小的电脑上，请限制每个测试：`(ulimit -v 2000000; timeout -s KILL 120 python -m tests.test_x)`。

## 依赖

- 在 `requirements.txt`（或 `requirements-voice.txt`）中添加带版本范围的软件包，设定上限，并用
  注释说明为什么需要。请确认其许可证与 GPL-3.0 兼容
  （[docs/en/THIRD-PARTY-LICENSES.md](docs/en/THIRD-PARTY-LICENSES.md)）。
- 用 `./aggiorna_lock.sh` 重新生成 lock（需要 [uv](https://github.com/astral-sh/uv)，仅此步骤）：
  已有的版本如无必要不会改变。要升级某一个：`./aggiorna_lock.sh --upgrade-package NOME`。
- 检查：`python lockcheck.py`（Linux x86_64/aarch64 和 Windows x64，Python 3.10–3.13）以及
  `pip-audit -r requirements-voice.lock --no-deps --disable-pip`。

## Pull request

- 每个请求只做一项更改，并说明改了什么、如何测试（命令和结果）。
- 如果用法有变化，请更新 `CHANGELOG.md` 和 `CHANGELOG.it.md`（“Unreleased” / «Non rilasciato» 一节）以及英语和
  意大利语文档。
- 绝不要包含 `.env` 文件、日志、聊天、会话、数据库、令牌或个人数据。提交之前：
  运行 `git diff --check` 和机密扫描，例如 `gitleaks git`。

## 报告安全问题

不要公开提交 issue：请按照 [SECURITY.md](SECURITY.zh.md) 操作。
