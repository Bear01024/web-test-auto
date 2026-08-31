# 接口功能测试用例生成工具

基于 **Python + Streamlit + FastAPI + LangChain** 的接口功能测试用例生成器：读取 OpenAPI 3.x 接口文档（JSON / YAML），
默认由**本地规则引擎**在文档解析后立即生成全部接口的正常与异常基础用例；DeepSeek 仅在用户主动点击时补充复杂业务场景，
并在 Web 页面按接口分 Tab 展示、支持 CSV / JSON / Markdown 导出。

> 工具只**生成与展示**用例，不实际发送 HTTP 请求。

## 功能

- **本地优先**：上传或选择 OpenAPI 文档后，为全部接口一次性生成确定性的基础用例；不配置 API Key 也可完整使用。
- **AI 按需增强**：侧边栏配置 DeepSeek API Key、模型与 Base URL 后，可增强当前接口或全部接口；每次只要求补充 2–4 条本地尚未覆盖的场景。
- **合并、去重与缓存**：本地用例始终保留，AI 用例按场景、请求和期望状态码去重；成功结果缓存在 `.cache/ai-cases/`，相同配置重复增强不再请求 API。
- **分 Tab 展示**：每个 Tab 对应一个接口（method + path），展示用例表格、请求体、期望状态与验证点，颜色区分正常/参数校验异常/业务资源异常/鉴权。
- **CSV 导出**：支持导出当前接口用例 CSV、全部用例 CSV，另保留全部用例 JSON / Markdown 导出。
- **HTTP API / Swagger**：`uvicorn api:app` 提供解析、本地生成、AI 增强与清缓存接口；`/docs` 为 Swagger UI。
- 自动解析 `$ref` 引用与 `allOf` 合并（含嵌套 schema、枚举、format、minLength、minimum、pattern 等约束）。
- 每个用例包含：接口信息（method/path/tag）、用例分类（正常/异常 + 细分类）、请求（path/query/headers/body）、期望（状态码/说明/验证点）。
- “包含鉴权用例”开关（默认开）：大模型提示词与内置规则均按此开关生成 token 缺失/无效类用例。
- 默认读取 `../ecommerce-simulation/docs/openapi.yaml`（项目内置文档），也可上传其他 `openapi.yaml` / `swagger.json`（OpenAPI 3.x）。
- 大模型额外读取同目录的 **接口补充说明**（`docs/接口补充说明.md`，独立于 Swagger）：按接口注入前置条件、业务异常码、副作用与建议场景。上传 OpenAPI 时可另传一份 `.md` / `.txt`。

## 环境要求

- Python 3.10+（本机使用 Python 3.11.9）
- 仅使用可选的 AI 增强时需要联网访问 DeepSeek API（如 `https://api.deepseek.com`）

## 安装与运行

```bash
cd api-test-case-generator
python -m venv .venv
venv\Scripts\activate        # Windows
# source .venv/bin/activate  # macOS / Linux
pip install -r requirements.txt
python -m streamlit run app.py
```

浏览器访问 `http://localhost:8501` 即可查看本地基础用例；填写 DeepSeek API Key 后可按需增强。

HTTP API（带 Swagger UI）与页面版共用同一套生成引擎：

```bash
python -m uvicorn api:app --reload --port 8000
```

- Swagger UI：`http://localhost:8000/docs`
- ReDoc：`http://localhost:8000/redoc`
- 规范：`http://localhost:8000/openapi.json` 或仓库内 `docs/openapi.yaml`
- 静态预览：在 `docs/` 目录起一个静态服务后打开 `swagger.html`（不要直接双击，`file://` 读不到 YAML）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 健康检查 |
| GET | `/v1/operations` | 列出内置电商文档中的接口 |
| POST | `/v1/parse` | 解析 OpenAPI 3.x（可传自定义文档） |
| POST | `/v1/generate` | 本地规则生成基础用例 |
| POST | `/v1/enhance` | 在本地用例上合并 AI 增量 |
| DELETE | `/v1/cache` | 清除 AI 缓存 |

省略请求体中的 `document` 时使用内置电商契约。Swagger UI 里直接 Try it out 即可：

```bash
curl -X POST http://localhost:8000/v1/generate -H "Content-Type: application/json" -d "{\"includeAuth\":true,\"method\":\"POST\",\"path\":\"/orders\"}"
```

本机（Windows）等效命令：

```powershell
C:\Users\bear\AppData\Local\Programs\Python\Python311\python.exe -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
.\.venv\Scripts\python.exe -m uvicorn api:app --reload --port 8000
```

## 运行测试

```bash
cd api-test-case-generator
python -m unittest discover -s tests -t . -v
```

测试覆盖：文档解析（13 个操作、引用解析、allOf 合并）、内置规则用例生成（每接口正常用例、异常场景覆盖、鉴权开关、
分类一致性、JSON 可序列化、ID 唯一）、**LangChain 生成路径**（JSON 提取、字段规范化、解析失败重试、正常用例兜底、ID 唯一）、
AI 缓存与合并去重、失败不落缓存、性能指标、**HTTP API / OpenAPI 契约**（健康检查、解析、本地生成、筛选、错误码、无 Key 增强回退），
以及 Streamlit 页面冒烟（13 个接口 Tab、本地结果、增强按钮、无异常）。

## 大模型生成说明

- 生成方式：AI 增强只发送当前接口定义、相关补充说明与已有本地场景摘要，模型最多返回 2–4 条增量用例。
- 解析失败会以更严格的提示重试一次；仍失败则保留完整本地基础用例并展示非阻塞提示，失败结果不会写入缓存。
- 缓存键包含接口定义、相关补充说明、模型、Base URL、鉴权选项和提示词版本，不包含 API Key；可在侧边栏手动清除。
- DeepSeek 兼容 OpenAI 协议，LangChain 使用 `ChatOpenAI`（`base_url` 默认 `https://api.deepseek.com`）。
- 默认使用系统代理设置；如需绕过系统代理，可在侧边栏启用「直连 DeepSeek」。

## 已知限制

- 仅支持 **OpenAPI 3.x**（JSON / YAML），暂不支持 Swagger 2.0。
- AI 增强质量取决于大模型输出；本地基础用例不会被 AI 覆盖。
- 内置文档 `openapi.yaml` 未声明 security，鉴权类用例的期望状态为通用约定（401/403），实际以服务实现为准。
