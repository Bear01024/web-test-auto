# Python client

由 Postman Collection `接口功能测试用例生成器 API` 关联的 OpenAPI 3.0 规范生成。

## 使用

先启动 API 服务：

```powershell
python -m uvicorn api:app --port 8000
```

然后调用客户端：

```python
from python_client import ApiTestCaseGeneratorClient, GenerateRequest

with ApiTestCaseGeneratorClient() as client:
    print(client.health())

    result = client.generate_cases(
        GenerateRequest(method="POST", path="/orders")
    )
    print(result["stats"])
```

AI 增强接口的 Key 建议通过请求头传递：

```python
from python_client import ApiTestCaseGeneratorClient, EnhanceRequest

with ApiTestCaseGeneratorClient() as client:
    result = client.enhance_cases(
        EnhanceRequest(method="POST", path="/orders", direct=True),
        deepseek_api_key="your-key",
    )
```

所有非 2xx 响应都会抛出 `ApiError`，其中包含 `status_code` 和解析后的 `body`。
