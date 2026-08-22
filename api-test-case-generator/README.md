# 接口功能测试用例生成工具

基于 **Python + Streamlit** 的接口功能测试用例生成器：读取 OpenAPI 3.x 接口文档（JSON / YAML），自动为每个接口生成**正常场景 + 常见异常场景**（参数缺失、参数为空、格式错误、类型错误、边界值、枚举非法、资源不存在、token 鉴权类）测试用例，并在 Web 页面展示、筛选、搜索，支持导出 JSON / Markdown。

> 工具只**生成与展示**用例，不实际发送 HTTP 请求。

## 功能

- 默认读取 `../ecommerce-simulation/docs/openapi.yaml`（项目内置文档），也可上传其他 `openapi.yaml` / `swagger.json`（OpenAPI 3.x）。
- 自动解析 `$ref` 引用与 `allOf` 合并（含嵌套 schema、枚举、format、minLength、minimum、pattern 等约束）。
- 每个用例包含：接口信息（method/path/tag）、用例分类（正常/异常 + 细分类）、请求（path/query/headers/body）、期望（状态码/说明/验证点）。
- 页面颜色区分：正常=绿、参数校验异常=橙、业务资源异常=红、鉴权类=紫；可按标签/方法/类型/分类/场景筛选 + 关键字搜索。
- “包含鉴权用例”开关（默认开）：对每个接口生成 token 缺失/无效/过期用例；文档未声明 security 时标注为通用约定。
- 下载全部用例：JSON / Markdown。

## 环境要求

- Python 3.10+（本机使用 Python 3.11.9）

## 安装与运行

```bash
cd api-test-case-generator
python -m venv .venv
venv\Scripts\activate        # Windows
# source .venv/bin/activate  # macOS / Linux
pip install -r requirements.txt
python -m streamlit run app.py
```

浏览器访问 `http://localhost:8501`。

本机（Windows）等效命令：

```powershell
C:\Users\bear\AppData\Local\Programs\Python\Python311\python.exe -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## 运行测试

```bash
cd api-test-case-generator
python -m unittest discover -s tests -t . -v
```

测试覆盖：文档解析（13 个操作、引用解析、allOf 合并）、用例生成（每接口正常用例、异常场景覆盖、鉴权开关、分类一致性、JSON 可序列化、ID 唯一）、Streamlit 页面冒烟。

## 生成规则摘要

- 正常用例：优先使用文档自带示例，否则按 schema 生成合法值；期望状态取响应定义中的首个 2xx。
- 参数缺失：逐个移除 required 字段（含嵌套 `customer.name` / `customer.address`）→ 期望 400。
- 参数为空：`minLength >= 1` 字段置空、必填请求体传 `{}` → 期望 400。
- 格式错误：`email` / `date-time` / `pattern` 非法 → 400（path 参数 404）。
- 类型错误 / 边界值（低于 minimum）/ 枚举非法 → 期望 400。
- 资源不存在：path 参数使用不存在的值（如 `id=999999`、`ORD9999999999999`）→ 期望 404。
- 鉴权类：token 缺失/无效/过期 → 期望 401/403。

## 已知限制

- 仅支持 **OpenAPI 3.x**（JSON / YAML），暂不支持 Swagger 2.0。
- 本项目 `openapi.yaml` 未声明 security，鉴权用例的期望状态为通用约定（401/403），实际以服务实现为准。
- 期望状态基于通用校验约定生成；个别接口的文档描述可能有特殊业务行为（如未知分类返回空列表、`qty<1` 按 1 处理），以实际实现为准。
