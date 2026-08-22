# 03 阶段 B 检查点：校对 `urlPath` 与定位健康

检查点原文：人工校对 `e2e-blueprint.json` 里每个 screen 的 `urlPath`；若 `healthIndex < 65`，先按 `locator-health.json` 补 `data-qa`。

本文整理自一次实际问答，针对仓库 `ecommerce-simulation`。  
生成蓝图的命令、`--` 参数含义见同目录《02-e2e蓝图是什么与如何校对urlPath》。

---

## 问：`screens` 是空的，是不是要补？怎么补？

**答：要补。** 脚本主要认 `src/pages`、React/Vue 这类结构，扫不到根目录的 `.html`，所以会得到 `"screens": []`。空蓝图不能用。

补法：

1. 列出浏览器会打开的 HTML（不要把 `navbar.html` 当成一页）。
2. 每个页面在 `screens` 里加一条，**至少先写对 `urlPath`**。
3. 再按契约补 `key`、`label`、`sources`、按钮、跳转、候选用例。

本仓库 6 个整页：

| `key` | `urlPath` | 文件 |
|-------|-----------|------|
| `home` | `/index.html` | `index.html` |
| `category` | `/category.html` | `category.html`（可带 `?type=`） |
| `product` | `/product.html` | `product.html`（可带 `?id=`） |
| `cart` | `/cart.html` | `cart.html` |
| `checkout` | `/checkout.html` | `checkout.html` |
| `invoice` | `/invoice.html` | `invoice.html`（可带 `?order=`） |

规则：根目录有 `xxx.html` → `urlPath` 就是 `/xxx.html`。  
查询参数不必写进 `urlPath` 本体，同一页仍算一个 screen，参数记在 journeys / cases 里。

---

## 问：这是 AI 生成的，检查点不是说人工校验 URL 吗？

**答：对，检查点要你自己对照，AI 代填不能代替校验。**

脚本猜空了，可以先有人（或 AI）按 HTML 文件名填草稿；**`urlPath` 对不对，仍要你打开蓝图 + 文件树核对。**

人工校验三步：

1. 看蓝图里的 `urlPath`（例如 `/cart.html`）
2. 看仓库里有没有对应文件（根目录 `cart.html`）
3. 问自己：打开这个站点时，地址栏是不是这条路径

再排除：

- `components/navbar.html`、`footer.html` 不应单独成为一条 screen
- `js/`、`css/` 不应出现在 `urlPath` 里

这一检查点只要求签核 `urlPath`。`widgets`、`journeys` 可以先不纠结。

---

## 问：`navbar.html`、`footer.html` 也是 HTML，为什么不是整页？

**答：是不是整页，不看扩展名是不是 `.html`，看「浏览器地址栏会不会单独打开它」。**

`.html` 只表示里面是 HTML 文本，可以是整页，也可以是碎片。

用 3 个问题判断：

1. **地址栏会不会出现它？**  
   `cart.html` 会；正常购物流程里不会单独打开 `components/navbar.html`。
2. **文件自己是不是完整文档？**  
   整页有 `<!DOCTYPE html>`、`<html>`、`<head>`、`<body>`。  
   `navbar.html` 开头是 `<span class="logo">…`，`footer.html` 开头是 `<footer>`，没有完整文档头。
3. **它是被谁加载的？**  
   `js/global.js` 用 `loadComponent` 把碎片塞进各页的 `#navbar`、`#footer`。它们是零件，不是房间。

蓝图里：整页单独一条 screen；碎片写进某页的 `sources`，不单独建 screen。

---

## 问：蓝图就是统计每页的 URL、按钮、文案？还有什么？

**答：差不多，但还多一层「准备测什么」。** 分成三块：

**1. 这一页是谁**  
`key` / `label`（名字）、`urlPath`（地址）、`sources`（源码文件）、`needsLogin` / `roles`（要不要登录）。本仓库没有登录，全是 `needsLogin: false`。

**2. 页上有什么（`widgets`）**

| 字段 | 是什么 |
|------|--------|
| `actions` | 可点的操作（按钮文案） |
| `navTargets` | 会跳到哪 |
| `forms` | 表单字段、是否必填 |
| `grids` | 列表/表格 |
| `overlays` | 弹窗、抽屉 |
| `endpoints` | 调用了哪些接口（本仓库无后端，是 `[]`） |

**3. 准备怎么测**  
`journeys`：跨页流程。  
`candidateCases`：建议写的用例草稿。

没有后两块就只是页面说明书；有了才是测试蓝图。具体怎么用 Playwright 点，是后面的 screen-model / spec。定位好不好点在 `locator-health.json`，不在蓝图里。

---

## 问：只要 `urlPath` 正确，元素、控件、用例就不用管了？脚本能保证那些都对吗？

**答：不是。** 检查点只规定这一步必须盯住的两件事，并不保证蓝图其余字段正确。

这一步强制：

1. 每个 screen 的 `urlPath` 对不对
2. `healthIndex` 够不够 65（不够就先补 `data-qa`）

`urlPath` 错了后面全废，所以先卡地址。`widgets`、`journeys`、`candidateCases` 是草稿，脚本和代填都可能漏或猜错。阶段 C 写 spec 时还要再对照页面。

| 现在检查点要你签核的 | 以后还要看的 |
|----------------------|--------------|
| `urlPath`、`healthIndex` | 按钮、表单、用例、怎么点 |

---

## 问：怎么知道 `healthIndex < 65` 要补 `data-qa`？这三个英文是什么？

**答：先打开定位报告看分数；低于 65 才给元素加测试专用标记。**

### `locator-health.json`

项目根的 **定位健康报告**。  
`locator` = 测试里怎么找到按钮/链接。  
`health` = 好不好找、稳不稳。

### `healthIndex`

报告 `overview` 里的分数（0–100）。本仓库当时是 **78**，算法大意是：可点元素里有多少已带稳定标记（`data-qa`、`id`、`aria-label` 等）。

检查点：**小于 65 才先补**。78 ≥ 65，**不用改代码**。

### `data-qa`

写在 HTML 元素上的 **测试专用属性**，让 Playwright 稳定点到它，不靠文案。

```html
<a href="index.html" data-qa="qa-cart-continue-shopping">Continue shopping</a>
```

---

## 问：如果要补，`data-qa` 加在哪？它是一个文件吗？

**答：不是文件。** 是加在按钮/链接标签上的属性，加到 **真正画出这个元素的源码** 里。

去哪加，看报告里的：

| 字段 | 意思 |
|------|------|
| `module` | 改哪个文件 |
| `lineNo` | 大约第几行 |
| `qaHook` | `data-qa="…"` 写成什么 |

本仓库若要补，是 JS 拼出来的 HTML 字符串：

- `js/cart.js` 约第 35 行：空购物车的 Continue shopping → `data-qa="qa-cart-continue-shopping"`
- `js/checkout.js` 约第 45 行：空结算的 Continue shopping → `data-qa="qa-checkout-continue-shopping"`

按钮若写在 `.html` 里，就改对应 `.html`。  
你现在分数 78，检查点不要求补；以上只说明「要补加在哪」。

---

## 问：`locator-health.json` 里同样内容出现两次，一次 `byFile` 一次 `actions`？

**答：不是两批问题，是同一批风险的两种排法。** 看 `overview.riskyTargets: 2`，真正要补的只有 2 条链接。

| 字段 | 按什么排 | 方便干什么 |
|------|----------|------------|
| `byFile` | 按文件分组 | 打开某个文件，看这文件有几处风险 |
| `actions` | 全部摊平 | 当待办清单，一条一条改 |

像通讯录：按部门看 vs 全公司名单。补的时候跟其中一份走即可，不要改两遍。

**`actions` = 「要动手改的清单」。** 这里的 action 是建议你做的动作（去补 `data-qa`），不是页面按钮。页面按钮在蓝图的 `widgets.actions`。

---

## 问：`locator-health.json` 里这些字段什么意思？（挑重点）

### `overview`（检查点主要看这）

| 字段 | 含义 | 本仓库当时 |
|------|------|------------|
| `healthIndex` | 定位健康分，检查点看这个 | 78 |
| `grade` | 按分数给的档 | B |
| `targetsFound` | 扫到多少个可点元素 | 9 |
| `healthyTargets` | 其中已经比较好定位的 | 7 |
| `riskyTargets` | 建议补标记的 | 2 |
| `filesChecked` | 有风险的文件数 | 2 |

78 ≈ 7 ÷ 9。

### 每条风险（`byFile` / `actions` 含义相同）

| 字段 | 含义 |
|------|------|
| `module` | 在哪个文件 |
| `lineNo` | 大约第几行 |
| `target` | 元素上的文案 |
| `tagName` | 标签类型，`a` = 链接 |
| `qaHook` | 建议的 `data-qa` 值 |
| `note` | 人话说明 |
| `riskCount` | 仅 `byFile`：该文件有几处风险 |

---

## 本仓库这一关结论

| 项 | 结论 |
|----|------|
| `urlPath` | 6 个整页路径与 HTML 文件名一致，人工验过即可过 |
| `healthIndex` | 78 ≥ 65，不补 `data-qa` |
| `screens` 曾为空 | 已按 6 个 HTML 手补；AI 填的仍须你核对 URL |
| 按钮/用例草稿 | 本检查点不验收，写 case 时再看 |
