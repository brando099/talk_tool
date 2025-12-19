# Repository Guidelines

## 项目结构与模块组织
仓库当前仅包含 `README.md` 与 `LICENSE`，因此新增代码请保持聚焦。将核心源码放进仓库根目录下的 `talk_tools/` 包，使调用路径固定为 `talk_tools.some_module`。可复用的 Agent 逻辑建议置于 `talk_tools/agents/`，命令行入口集中在 `talk_tools/cli.py`。共享配置放在 `talk_tools/config/`，轻量素材（提示词模板、示例对话）放在 `assets/` 并在代码中引用文件而非硬编码。`tests/` 目录按照与源码一致的包层级组织，方便定位夹具与快照。

## 构建、测试与开发命令
- `python -m venv .venv && source .venv/bin/activate`：创建隔离虚拟环境后再安装依赖。
- `pip install -r requirements.txt`：安装运行与开发依赖，依赖调整时同步更新此文件。
- `pytest -q`：执行快速单测，可用 `-k 模式` 精准定位失败用例。
- `python -m build`：生成 sdist 与 wheel，发布前验证打包元数据。

## 代码风格与命名约定
遵循 PEP 8：四空格缩进、约 88 字符软限制；函数使用描述性 snake_case，公共类 PascalCase，跨 Agent 常量用 UPPER_SNAKE_CASE。公开 API 应写类型注解，结构化消息优先使用 dataclasses。提交前运行 `ruff check .` 与 `ruff format .` 确保风格统一；缓存目录已在 `.gitignore` 中，无需额外配置。Docstring 采用祈使句，字符串格式化优先使用 f-string。

## 测试指引
使用 pytest，文件命名遵循 `tests/test_<module>.py`。将 Agent 行为按照场景拆分为测试类（示例：`class TestSummaries`），并在 `tests/data/` 中维护黄金快照以锁定输出格式。通过参数化案例覆盖错误路径。合并前确认覆盖率不下降，可运行 `pytest --cov=talk_tools` 并查看本地 `htmlcov/` 报告。

## 提交与 Pull Request 指南
提交信息使用简短祈使句（如 “Add summarizer agent skeleton”），相关改动保持在同一提交，必要时在正文列出影响或 TODO。PR 需说明动机、关联 issue 或设计文档，并注明测试结果（`pytest`、lint）；涉及对话输出变更时附上截图或对话记录。遇到破坏性更新需明确标注，并在修改共享 Agent 接口时请求领域 Reviewer 参与。
