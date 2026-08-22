# 08 拿不准时如何与 Agent 交互（含本 Skill）

本文整理自 A→D 已经跑完之后的问答。针对仓库 `ecommerce-simulation` 与 Skill `playwright-e2e-builder`。

**原则：自己拿不准改 B、改 C 还是新建旅程时，先对齐事实，再下施工提示词。不要重开四阶段。**

---

## 问：A→D 都做过了，店好像改了，我该怎么办？

**答：把四阶段当成已经落地的基线，增量只动变化的那一层。** 不是再从 `profile_project.py` 走一遍。

跨页 spec 也不是等 UI 重构才建。第一次阶段 C 就该按蓝图写出 `qa/ui-automation/cases/journeys/`（本仓库已有 `p0-checkout-path.spec.ts`）。重构或新功能只是**以后可能再多一段或改一段**。

| 你感觉到的 | 实际常是 | 先动哪 |
|------------|----------|--------|
| 测试红了、按钮找不到 | 换皮 / 文案 / class | 只改 C 的 screen-model（spec 里写死的定位一并改） |
| 地址变了、一页变两页、主按钮没了 | 地图变了 | 先改 B 的 JSON，再增量改 C |
| 多了一条用户主路径 | 产品增量 | 蓝图加 journey → 再加 `journeys/*.spec.ts` |
| 静态 HTML 换成 React | 换栈 | 才重跑 A，再 B、C 配置 |

拿不准上表哪一行时：**先和 Agent 对话，明确说不要改文件。**

---

## 问：怎么用这个 Skill？不确定时还要提 Skill 名吗？

**答：要。** 对话里带上 `playwright-e2e-builder`，Agent 才按四阶段产物（蓝图、model、journeys 目录约定）来想，而不是随便写一套 Playwright。

本仓库 Skill 路径：`.cursor/skills/playwright-e2e-builder/`  
命令与各阶段提示词：`qa-help/07-UI自动化skill四阶段命令与提示词.md`

不确定改哪时，Skill 的用法是：

1. **当校对助手**（只读蓝图 + 你的观察/截图）
2. 你拍板是换皮还是换地图
3. **再当施工**（只改 JSON，或只写 journeys，或只修定位）
4. 你明确要求后才跑测 / `quality_gate` / 更新 brief

不要一上来说「按 Skill 重新生成 qa/ui-automation」。那会冲掉已有 P0。

手工看店时静态站不会自己开（跑测结束 Playwright 会关掉临时服务）。本机：

```powershell
python -m http.server 4173 --bind 127.0.0.1
```

浏览器打开 `http://127.0.0.1:4173/checkout.html` 这类带 `.html` 的路径。空车时结算页能开，但表单是灰的，这是店的逻辑，不是地图坏了。

---

## 问：我连地址、页数、主按钮变没变都不知道，第一句怎么说？

**答：先发「只对照、不改文件」。** 把浏览器观察或截图附上。

```text
按 playwright-e2e-builder 帮我对一下，不要改任何文件，不要写 spec，不要跑测试或 quality_gate。

我刚走完购买路径，不确定地址、页数、主按钮有没有变。
请只对照 e2e-blueprint.json 里相关 screen 的 urlPath、widgets.actions、journeys.sequence/outcome，
和我下面的观察（或截图）逐条说：对得上 / 对不上。
```

观察可按需填写（有哪条写哪条）：

- 地址栏现在是：…
- 我点了哪个主按钮：…
- 点完还在同一页，还是新开了一页 / 新标签：…
- 截图（Thank you、发票、空车都可以）

Agent 应给出类似结论：

- `urlPath` 仍是 `/checkout.html`，仍有 Place Order → **只修 C 定位，不动蓝图**
- 少了 Place Order、多了「下一步」和新 URL → **先改 B**
- 仍看不清 → 再要一张**带地址栏**的截图，或列出你该打开哪几个 URL

蓝图里一次只对**你刚走过的那一个** `screens[]` 对象，不要把 189 行当小说读。必对字段见下一节。

---

## 问：JSON 要对哪些字段？outcome 是眼前那一帧吗？

**答：对地图用这些字段；`outcome` 不是点完按钮当时的截图。**

| 浏览器里 | JSON |
|----------|------|
| 地址栏路径 | `urlPath` |
| 主按钮 / 主链接 | `widgets.actions` |
| 要填的框 | `widgets.forms[].fieldName` |
| 点完会去哪 | `widgets.navTargets` |
| 列表 / 卡片墙 | `widgets.grids` |
| 弹窗 | `widgets.overlays` |
| 跨页怎么走 | 该页 `journeys[].sequence` |
| 走完算成功 | 该页 `journeys[].outcome` |

`sequence` = 过程；`outcome` = 这段旅程的**验收标准**（业务上做成了没有）。

本仓库结算草稿曾写：`打开 /invoice.html?order=… 且购物车清空`。意思是下单成功后应能看到带订单号的发票，并且车空了。实际是：Place Order 后地址仍是 `/checkout.html`（Thank you），再点 Open Invoice（常新标签），空车要另开 `/cart.html` 看。发票页没有购物车图标。校对时认「最终能成立」，不要要求 Place Order 后地址栏立刻变成发票。

可先 squint：`candidateCases`。可忽略：`sources`、`needsLogin`、`roles`、`endpoints`（本店为空）、`meta`。

---

## 问：听完 Agent 的对照，下一句施工提示词怎么选？

**答：按对照结论选一条，范围写死，并禁止重写已有 P0。**

**只是换皮 / 定位碎了：**

```text
按 playwright-e2e-builder：按失败或对照结果改 screen-model 定位（spec 里写死的选择器一并改）。
不要改 e2e-blueprint.json，不要新建 journeys，不要重写已有 P0。
只写代码，不要跑 quality_gate / Playwright，除非我明确说跑。
```

**地图变了（先只改图纸）：**

```text
按 playwright-e2e-builder：只更新 e2e-blueprint.json 的 urlPath / widgets.actions / journeys.sequence 与 outcome。
不要改 qa/ui-automation 里的 spec。
```

图纸人对之后再补旅程：

```text
按蓝图 journeys 在 qa/ui-automation/cases/journeys/ 写跨页 spec，
单页 render/behavior 仍留在各页 spec，不要把主路径堆进 home.spec.ts。
只补「……」这一段（新建 journeys 文件，或只改 p0-checkout-path 里对应 step）。
不要重写已有 P0。
只写代码，不要跑 quality_gate / Playwright，除非我明确说跑。
```

把「……」换成蓝图里的 `journeys[].title`。

**本仓库现在不必发补旅程：** 主路径已在 `cases/journeys/p0-checkout-path.spec.ts`，`home.spec.ts` 也没有堆整条购买路。等蓝图真多了一段新 journey，或单页 spec 被写胖了，再发。

**你确认代码看起来对了，才跑 D**（或自己先 `npm run qa:ui`）：

```text
按 playwright-e2e-builder 跑 qa:ui；若失败按 run-triage.json 的 bucket 修 targeting/timing。
通过后刷新 quality-scorecard.json 与 stakeholder-brief.md。
不要重写未失败的 case。
```

换栈（`uiStack` / 启动方式变了）才重跑阶段 A 的 `profile_project.py`。换 CSS 不算。

---

## 问：新旅程是不是只有重构才会有？

**答：不是。** 第一次 C 就该有主路径跨页 spec。之后新建 `journeys/*.spec.ts` 通常是：

- 产品加了新主流程（例如从发票再买一单）
- 重构把一页拆成两页，sequence 对不上了
- 第一次 C 故意没写的 P1 路径，现在要补

只换皮、路径和步骤还在 → **不要**新建跨页，修 model 即可。

`home.spec.ts` 是首页单页用例（打开、导航、点分类就停）。从首页买到 Thank you 放在 `cases/journeys/`，不要堆进首页 spec。

---

## 和四阶段速查的关系

命令、第一刀/第二刀 C、门禁与 brief：见 `07-UI自动化skill四阶段命令与提示词.md`。

本文是 **A→D 之后的增量口令**：拿不准 → 对照提示词 → 再选改 B / 改 C / 补 journeys / 跑 D。

为何蓝图对了测试仍红：`09-B对C错-跑测只执行model.md`。
