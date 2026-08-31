# 接口功能测试用例生成器 API 测试用例

依据：`openapi.yaml`（OpenAPI 3.0.3，版本 1.0.0）  
服务地址：`http://localhost:8000`  
说明：文档未定义 `securitySchemes`，因此没有强制登录 Token 鉴权用例；`X-DeepSeek-API-Key` 为 `/v1/enhance` 的可选增强参数，缺失不应导致 401/403。

| 用例ID | 接口 | 测试场景 | 输入数据 | 预期响应状态 | 预期关键返回 |
|--------|------|---------|----------|-------------|------------|
| TC-001 | GET /health | 健康检查正常 | 无 | 200 | JSON 符合 `HealthOut`；`status="ok"`；包含 `service`、`version`、`builtinDocument`、`builtinNotes` |
| TC-002 | GET /health | 明确接收 JSON | Header：`Accept: application/json` | 200 | `Content-Type` 为 JSON；响应符合 `HealthOut` |
| TC-003 | GET /v1/operations | 正常列出内置文档全部接口 | 无 | 200 | JSON 符合 `ParseResponse`；包含 `docLabel`、`info`、`operations` |
| TC-004 | GET /v1/operations | 校验文档信息结构 | 无 | 200 | `info` 包含字符串类型的 `title`、`version`、`description` |
| TC-005 | GET /v1/operations | 校验操作列表元素结构 | 无 | 200 | 每个 operation 至少包含 `method`、`path`、`operationId`、`tag`；`parameters` 为数组 |
| TC-006 | POST /v1/parse | 空对象，使用内置文档 | Body：`{}` | 200 | 返回内置文档的 `docLabel`、`info` 和非空 `operations` |
| TC-007 | POST /v1/parse | 显式空文档，使用内置文档 | Body：`{"document":""}` | 200 | 返回内置文档解析结果；结构符合 `ParseResponse` |
| TC-008 | POST /v1/parse | 解析最小合法 YAML OpenAPI 文档 | Body：`{"document":"openapi: 3.0.3\\ninfo:\\n  title: Demo\\n  version: 1.0.0\\npaths: {}"}` | 200 | `info.title="Demo"`；`info.version="1.0.0"`；`operations=[]` |
| TC-009 | POST /v1/parse | 解析合法 JSON OpenAPI 文档 | Body：`{"document":"{\\"openapi\\":\\"3.0.3\\",\\"info\\":{\\"title\\":\\"Demo\\",\\"version\\":\\"1.0.0\\"},\\"paths\\":{}}"}` | 200 | 正确识别 JSON 文档；`operations=[]` |
| TC-010 | POST /v1/parse | 解析含单个 operation 的文档 | Body：合法 OpenAPI 文本，含 `GET /pets` 和 `operationId: listPets` | 200 | `operations` 仅含一项；其 `method`、`path`、`operationId` 与文档一致 |
| TC-011 | POST /v1/parse | 请求体缺失 | 无 Body | 422 | JSON 符合 `HTTPValidationError`；`detail` 指向 body |
| TC-012 | POST /v1/parse | 请求体为 JSON null | Body：`null` | 422 | 返回 `HTTPValidationError.detail`，说明请求体不可为 null |
| TC-013 | POST /v1/parse | 请求体类型错误 | Body：`[]` | 422 | 返回 `HTTPValidationError.detail`，说明应为对象 |
| TC-014 | POST /v1/parse | document 类型错误 | Body：`{"document":123}` | 422 | `detail` 定位到 `document`，包含 `loc`、`msg`、`type` |
| TC-015 | POST /v1/parse | includeAuth 类型错误 | Body：`{"includeAuth":{"value":true}}` | 422 | `detail` 定位到 `includeAuth` |
| TC-016 | POST /v1/parse | 禁止未定义字段 | Body：`{"unknown":"value"}` | 422 | `detail` 指出额外字段不允许（`additionalProperties: false`） |
| TC-017 | POST /v1/parse | 文档文本不是 YAML/JSON | Body：`{"document":"::invalid: [yaml"}` | 400 | JSON 符合 `ErrorBody`；包含非空 `code`、`message` |
| TC-018 | POST /v1/parse | 文档缺少 OpenAPI 必需结构 | Body：`{"document":"foo: bar"}` | 400 | 返回 `ErrorBody`，说明文档无效或不受支持 |
| TC-019 | POST /v1/parse | notes 为 null 边界 | Body：`{"notes":null}` | 200 | 接受 null；返回内置文档解析结果 |
| TC-020 | POST /v1/parse | method 与 path 成对筛选 | Body：`{"method":"POST","path":"/v1/generate"}` | 200 | `operations` 仅返回匹配的接口（若筛选应用于解析结果） |
| TC-021 | POST /v1/parse | 仅传 method，违反成对规则 | Body：`{"method":"POST"}` | 400 | `ErrorBody`；`code`、`message` 说明 method/path 必须成对 |
| TC-022 | POST /v1/parse | 仅传 path，违反成对规则 | Body：`{"path":"/v1/generate"}` | 400 | `ErrorBody`；`code`、`message` 说明 method/path 必须成对 |
| TC-023 | POST /v1/parse | operationId 优先于 method/path | Body：`{"operationId":"health","method":"POST","path":"/v1/generate"}` | 200 | 仅返回 `operationId="health"` 的操作 |
| TC-024 | POST /v1/generate | 空对象，生成内置文档全部基础用例 | Body：`{}` | 200 | JSON 符合 `GenerateResponse`；`source="rules"`；`cases` 非空；`stats.total=cases` 数量 |
| TC-025 | POST /v1/generate | 关闭鉴权类用例生成 | Body：`{"includeAuth":false}` | 200 | 返回规则用例；结果不包含 token 缺失/无效/过期场景 |
| TC-026 | POST /v1/generate | 按 method/path 筛选单接口 | Body：`{"method":"POST","path":"/v1/parse"}` | 200 | `stats.operations=1`；所有 case 的 `method="POST"`、`path="/v1/parse"` |
| TC-027 | POST /v1/generate | 按 operationId 筛选单接口 | Body：`{"operationId":"parseDocument"}` | 200 | `stats.operations=1`；所有 case 的 `operationId="parseDocument"` |
| TC-028 | POST /v1/generate | operationId 覆盖 method/path 条件 | Body：`{"operationId":"health","method":"POST","path":"/v1/parse"}` | 200 | 仅生成 `operationId="health"` 的用例 |
| TC-029 | POST /v1/generate | 自定义合法文档生成用例 | Body：`{"document":"<含 GET /pets 的合法 OpenAPI 3.x 文本>"}` | 200 | `stats.operations=1`；`cases` 对应 `GET /pets`；`source="rules"` |
| TC-030 | POST /v1/generate | 自定义文档并传空 notes | Body：`{"document":"<合法 OpenAPI 3.x 文本>","notes":""}` | 200 | 正常生成；不自动注入内置补充说明 |
| TC-031 | POST /v1/generate | 请求体缺失 | 无 Body | 422 | 返回 `HTTPValidationError.detail` |
| TC-032 | POST /v1/generate | 非法自定义文档 | Body：`{"document":"not: [valid"}` | 400 | 返回 `ErrorBody`；包含 `code`、`message` |
| TC-033 | POST /v1/generate | method/path 仅提供 method | Body：`{"method":"POST"}` | 400 | `ErrorBody` 说明筛选参数必须成对 |
| TC-034 | POST /v1/generate | method/path 仅提供 path | Body：`{"path":"/v1/parse"}` | 400 | `ErrorBody` 说明筛选参数必须成对 |
| TC-035 | POST /v1/generate | 筛选不存在的 method/path | Body：`{"method":"GET","path":"/not-exists"}` | 404 | 返回 `ErrorBody`；说明未找到目标接口 |
| TC-036 | POST /v1/generate | 筛选不存在的 operationId | Body：`{"operationId":"notExists"}` | 404 | 返回 `ErrorBody`；说明未找到目标接口 |
| TC-037 | POST /v1/generate | method 类型错误 | Body：`{"method":123,"path":"/v1/parse"}` | 422 | `detail` 定位到 `method` |
| TC-038 | POST /v1/generate | includeAuth 为 null | Body：`{"includeAuth":null}` | 422 | `detail` 定位到 `includeAuth`，布尔字段不接受 null |
| TC-039 | POST /v1/generate | 未定义字段注入 | Body：`{"includeAuth":true,"extra":1}` | 422 | `detail` 指出额外字段不允许 |
| TC-040 | POST /v1/generate | 校验用例对象必需字段 | Body：`{"operationId":"parseDocument"}` | 200 | 每条 case 包含 `id`、`operationId`、`method`、`path`、`tag`、`title`、`case_type`、`category`、`scenario`、`request`、`expected` |
| TC-041 | POST /v1/generate | 校验枚举与统计一致性 | Body：`{}` | 200 | `case_type` 仅为“正常/异常”；`category` 为声明枚举；`stats.normal + stats.abnormal = stats.total` |
| TC-042 | POST /v1/generate | 校验请求和预期结构 | Body：`{"operationId":"generateCases"}` | 200 | `request` 含 `method`、`path`；`expected.status` 为字符串；`expected.checkPoints` 为字符串数组（存在时） |
| TC-043 | POST /v1/enhance | 无 API Key 时降级为本地用例 | Body：`{}`；不传 `X-DeepSeek-API-Key` | 200 | 本地基础用例仍返回；`warnings` 说明未提供 Key；不返回 5xx |
| TC-044 | POST /v1/enhance | Header 提供有效 API Key | Header：`X-DeepSeek-API-Key: <valid-key>`；Body：`{"operationId":"generateCases"}` | 200 | 返回基础用例及可用 AI 增量；`source` 为 `hybrid`、`hybrid_cache` 或 `mixed`；`warnings` 为数组 |
| TC-045 | POST /v1/enhance | Body 提供有效 API Key | Body：`{"apiKey":"<valid-key>","operationId":"generateCases"}` | 200 | 正常尝试 AI 增强；API Key 不出现在响应或缓存相关字段中 |
| TC-046 | POST /v1/enhance | Header Key 优先于 Body Key | Header：`X-DeepSeek-API-Key: <header-key>`；Body：`{"apiKey":"<body-key>","operationId":"generateCases"}` | 200 | 使用 Header Key；正常返回 `GenerateResponse`，且不泄露任一 Key |
| TC-047 | POST /v1/enhance | 空 Header Key 边界 | Header：`X-DeepSeek-API-Key:`；Body：`{}` | 200 | 视为未提供有效 Key并返回本地用例；`warnings` 给出原因 |
| TC-048 | POST /v1/enhance | 无效/过期 API Key | Header：`X-DeepSeek-API-Key: <invalid-key>`；Body：`{"operationId":"generateCases"}` | 200 | AI 失败不变成 5xx；返回本地用例并在 `warnings` 说明失败 |
| TC-049 | POST /v1/enhance | AI 服务不可达时降级 | Body：`{"apiKey":"<key>","baseUrl":"http://127.0.0.1:1","direct":true,"operationId":"health"}` | 200 | 返回本地用例；`warnings` 记录 AI 调用失败；不返回 5xx |
| TC-050 | POST /v1/enhance | 使用默认模型与 Base URL | Body：`{"apiKey":"<valid-key>","operationId":"health"}` | 200 | 使用默认 `deepseek-v4-flash` 和 `https://api.deepseek.com`；响应符合 `GenerateResponse` |
| TC-051 | POST /v1/enhance | 模型名别名/大小写归一化 | Body：`{"apiKey":"<valid-key>","model":"DEEPSEEK-V4-FLASH","operationId":"health"}` | 200 | 已知别名归一化处理；返回增强结果或带 warnings 的本地结果 |
| TC-052 | POST /v1/enhance | direct=true 直连 | Body：`{"apiKey":"<valid-key>","direct":true,"operationId":"health"}` | 200 | 不走系统 HTTP 代理；返回增强结果或带 warnings 的本地结果 |
| TC-053 | POST /v1/enhance | 缓存命中 | 前置：相同文档、接口、模型已有成功 AI 缓存；Body：对应相同请求 | 200 | `source="hybrid_cache"` 或包含缓存来源；`stats.cacheHits>0` |
| TC-054 | POST /v1/enhance | 更换 API Key 不改变缓存键 | 前置：已有成功缓存；Body 与缓存请求相同但使用另一有效 Key | 200 | 仍可命中相同缓存；响应不泄露 API Key |
| TC-055 | POST /v1/enhance | 请求体缺失 | 无 Body | 422 | 返回 `HTTPValidationError.detail` |
| TC-056 | POST /v1/enhance | apiKey 类型错误 | Body：`{"apiKey":123}` | 422 | `detail` 定位到 `apiKey` |
| TC-057 | POST /v1/enhance | direct 类型错误 | Body：`{"direct":{"enabled":true}}` | 422 | `detail` 定位到 `direct` |
| TC-058 | POST /v1/enhance | baseUrl 为 null | Body：`{"baseUrl":null}` | 422 | `detail` 定位到 `baseUrl` |
| TC-059 | POST /v1/enhance | 非法文档 | Body：`{"document":"invalid: ["}` | 400 | 返回 `ErrorBody`；包含 `code`、`message` |
| TC-060 | POST /v1/enhance | method/path 不成对 | Body：`{"method":"POST"}` | 400 | 返回 `ErrorBody`，说明必须成对 |
| TC-061 | POST /v1/enhance | 目标 operationId 不存在 | Body：`{"operationId":"notExists"}` | 404 | 返回 `ErrorBody`，说明未找到目标接口 |
| TC-062 | POST /v1/enhance | 超长 notes 边界 | Body：`{"notes":"<大段 Markdown 文本>","operationId":"health"}` | 200 | 在契约未规定长度上限时应被接受；返回结果或 warnings，不出现未声明的 413 |
| TC-063 | DELETE /v1/cache | 正常清空 AI 缓存 | 前置：缓存目录中存在若干成功 AI 缓存；无 Body | 200 | JSON 符合 `CacheClearResponse`；`removed` 为整数且大于 0 |
| TC-064 | DELETE /v1/cache | 缓存为空时清理 | 前置：缓存为空；无 Body | 200 | `removed=0` |
| TC-065 | DELETE /v1/cache | 重复清理幂等性 | 连续调用两次 | 200 | 第二次仍成功且 `removed=0` |
| TC-066 | DELETE /v1/cache | 校验删除范围 | 前置：缓存目录含 AI 缓存，项目其他文件存在；无 Body | 200 | 仅清除 AI 缓存；项目文档、源码及其他文件不受影响；`removed` 与实际删除缓存数一致 |

## 待确认项

- OpenAPI 只声明了部分 HTTP 状态和响应 Schema，没有声明各业务错误的精确 `ErrorBody.code` 值；执行时应先与开发确认错误码字典，再补充精确断言。
- 文档未声明请求体大小、`document`/`notes`/`model`/`baseUrl` 的最大长度，因此超大载荷的精确阈值和是否返回 413 无法仅由契约确定。
- 文档未声明任何必需 Token 鉴权，也未声明 401/403 响应；若部署层另有网关鉴权，需要补充网关契约后再生成对应鉴权用例。
- TC-020 对 `/v1/parse` 是否应用筛选条件需结合实现确认；描述中的全局“筛选”规则暗示会应用，但接口摘要只写“解析 OpenAPI 文档”。
