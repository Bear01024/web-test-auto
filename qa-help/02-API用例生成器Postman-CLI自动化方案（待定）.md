# API用例生成器与Postman CLI自动化方案（待定）

> 状态：方案草案，等待后续确认。
>
> 关联方法论：[01-敏捷原型驱动测试完整流程](./01-敏捷原型驱动测试完整流程.md)
>
> 本文只记录候选实现方案，不表示转换器已经实现，也不要求当前项目立即采用。

## 1. 背景与现状

当前API用例生成器能够读取OpenAPI 3.x和接口补充说明，通过本地规则及按需AI增强生成结构化接口测试用例，并导出CSV、JSON和Markdown。

现有用例已经包含：

- 用例ID、接口operationId、方法、路径和Tag。
- 正常或异常类型、场景、标题、优先级和前置条件。
- Query、Header、请求体和具体请求路径。
- 预期状态码、预期说明和中文校验点。

目前尚未实现：

- Postman Collection确定性转换器。
- Postman Environment模板生成器。
- 可供Postman执行的结构化断言。
- Collection和Environment下载入口。
- Postman CLI调用及结果归一化。
- Collection结构、确定性和实际执行的自动化验证。

`python_client/`中的Postman说明表示客户端曾从已有Collection生成，不等于生成器已经具备用例到Collection的导出能力。

## 2. 候选正式链路

```text
OpenAPI及接口补充说明
→ API用例生成器
→ 结构化接口用例
→ 规范化并合并到test-cases.yaml
→ 确定性Collection转换器
→ Postman Collection及Environment模板
→ Postman CLI执行
→ execution-results.json、JUnit及HTML报告
```

简化职责关系：

```text
API用例生成器
├── 生成结构化测试用例
├── 确定性导出Postman Collection
└── 交由Postman CLI执行

Postman MCP：仅在需要操作Postman工作区时启用
```

正式自动化不依赖Postman MCP。MCP只用于让Codex读取或修改Postman工作区、同步团队Collection、维护云端Environment或进行交互式调试。即使MCP不可用，版本化Collection也应能够由CLI独立执行。

## 3. 建议的数据模型调整

当前 `Expected.checkPoints` 是适合评审和报告的中文文本，不适合直接作为确定性脚本输入。建议保留中文校验点，同时增加机器可执行的结构化断言。

候选结构：

```yaml
expected:
  status: "400"
  description: 参数校验失败
  checkPoints:
    - 响应 400
    - code=VALIDATION_ERROR
    - details 包含 customer.name
  assertions:
    - type: status
      operator: equals
      expected: 400
    - type: json-path
      path: $.code
      operator: equals
      expected: VALIDATION_ERROR
    - type: json-path
      path: $.details
      operator: contains
      expected: customer.name
```

建议首版断言类型：

- `status`：等于、属于集合或状态码范围。
- `json-path`：等于、包含、存在或不存在。
- `response-time`：小于指定毫秒数。
- `json-schema`：可选，根据OpenAPI响应Schema校验。

无法可靠转换的自然语言校验点继续作为人工校验说明，不自动生成强断言，也不得伪造成已经自动化覆盖。

## 4. Collection与Environment导出规则

### 4.1 Postman Collection

- 使用固定Collection Schema版本，并在自动化测试中校验生成结果。
- 按Tag或接口模块组织文件夹，同一策略在项目内保持稳定。
- 每条正式用例生成一个请求，名称包含用例ID和标题。
- URL使用 `{{baseUrl}}` 拼接具体请求路径。
- Query、Header和JSON Body来自结构化用例，不从中文步骤反向推断。
- `pm.test`脚本只由结构化断言生成。
- 相同输入必须得到语义一致、顺序稳定的Collection。
- 不把Token、API Key、密码或其他真实秘密写入Collection。

### 4.2 Postman Environment模板

- 至少包含 `baseUrl`。
- 根据实际接口按需提供Token等变量名，但默认值留空。
- 只提交模板和非敏感默认值；真实值由本机安全配置或CI密钥注入。
- 本地、测试、预发布环境使用不同Environment文件或CI变量，不复制Collection。

### 4.3 推荐资产目录

```text
qa/api-automation/
├── converters/
├── collections/
├── environments/
├── test-data/
└── artifacts/
```

## 5. Postman CLI执行与结果回写

通用执行方式：

```text
postman collection run <collection-file> -e <environment-file> -r cli,json,junit,html
```

报告用途：

- CLI：开发和流水线实时反馈。
- JSON：归一化为项目的 `execution-results.json`。
- JUnit：供CI展示测试通过、失败和错误。
- HTML：供测试人员查看执行证据和失败详情。

结果归一化时通过请求名称、断言名称或元数据中的用例ID建立追踪关系，并保存执行批次、版本、环境、状态、实际结果、失败原因、耗时和证据路径。每次执行新增记录，不覆盖历史。

## 6. 候选实施阶段与工作量

### 阶段A：基础可执行版，预计0.5至1个工作日

- 生成Collection和Environment JSON。
- 支持方法、URL、Query、Header和JSON Body。
- 生成状态码断言。
- 增加Streamlit下载入口。
- 使用已安装的Postman CLI完成本地冒烟。

### 阶段B：稳定V1，预计2至3个工作日

- 增加结构化断言模型。
- 支持JSON字段、状态集合和响应时间断言。
- 保证输出顺序和内容确定性。
- 增加Collection Schema、断言映射和CLI执行测试。
- 输出JSON、JUnit和HTML报告并归一化执行结果。
- 增加鉴权变量占位符和敏感信息检查。

### 阶段C：通用增强版，预计4至7个工作日

- 响应Schema校验。
- 跨接口数据提取和传递。
- 前置数据、清理脚本和失败恢复。
- 文件上传、多种Content-Type和复杂鉴权。
- 更完整的CI质量门禁和增量回归选择。

当前项目以OpenAPI和JSON接口为主，候选默认选择阶段B，不在首版覆盖OAuth、文件上传和复杂跨接口链路。

## 7. 候选验收标准

- 相同输入连续导出两次，Collection除允许的生成时间字段外完全一致；建议首版不写生成时间。
- 每条正式接口用例都能在Collection中找到唯一请求，并保留用例ID。
- 方法、路径、Query、Header和Body与结构化用例一致。
- 状态码和结构化响应断言能够生成有效的 `pm.test`。
- Environment模板不包含真实密钥。
- Postman CLI可以在不启用MCP、不登录Postman工作区的情况下执行本地Collection。
- 故意制造断言失败时，CLI返回失败，JUnit和HTML能够定位关联用例。
- CLI结果能够按用例ID归一化到 `execution-results.json`。
- 未被结构化的中文校验点明确标记为人工校验，不计入自动化覆盖率。

## 8. 后续待敲定事项

1. 首版只做基础状态与JSON字段断言，还是同时加入OpenAPI响应Schema校验。
2. `test-cases.yaml`是否继续作为唯一权威用例源，生成器JSON仅作为导入中间格式。
3. Collection采用的固定Schema版本，以及是否要求Postman工作区Native Git兼容。
4. 导出能力只放在Streamlit下载入口，还是同时增加HTTP API导出接口。
5. 鉴权首版是否仅提供Bearer变量，还是同时支持API Key等OpenAPI security scheme。
6. CLI由生成器提供一键执行入口，还是只生成资产并由独立脚本或CI负责执行。
7. CLI JSON结果到 `execution-results.json` 的字段映射和历史保存策略。
8. 复杂业务校验点采用结构化规则、项目插件还是继续保留人工校验。

在以上事项确认前，本方案保持草案状态，不进入正式实现和默认交付标准。
