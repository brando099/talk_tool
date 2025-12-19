# Talk Tools

Talk Tools 是一个用于实验多 Agent 协作与命令行工具集成的 Python 项目骨架，包含：

- `talk_tools/`：核心包，内含 CLI、Agent 抽象与配置加载器。
- `tests/`：pytest 测试样例，展示如何调用 CLI 与公共 API。
- `assets/`：后续可放置提示词模板、对话样例等轻量资源。

## 快速开始

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
talk-tools --version
```

## 运行 UUTalk 登录 + WS 示例

首次运行请先安装依赖（见上），然后在有外网与扫码能力的终端执行：

```bash
python -m talk_tools.main
```

该脚本会提示扫码登录，成功后自动建立 WebSocket 连接，并进入控制台发送模式：

- 默认使用预设的 `channelID=59ae5a30bcf34c349b135b9c8fccac86`、`channelType=1`。
- 输入消息回车发送，输入 `/quit` 退出发送模式。

WASM 文件已默认从 `assets/hmac_signer_bg.c51da387c65b1674ac48.wasm` 读取，如需自定义路径可修改 `UuutalkApiClient._init_wasm` 的参数。

更多贡献说明请参阅 `AGENTS.md`。
