# 07 四阶段：命令与提示词（本仓库）

按学习时间阅读 `qa-help/`：`01` 画像 → `02`–`03` 蓝图 → `04`–`06` 落地 → 本文命令速查 → `08` 迭代时怎么跟 Agent 说 → `09` B 对为何 C 仍会错 → `10` 建议与 Cursor 触发语。

全程在项目根执行。先复制这一行：

```powershell
cd d:\Bear\Coding\TEST\Web-test-auto\ecommerce-simulation
```

- 用 `python`，不要用 Linux 的 `python3`（除非你机器只有 python3）。
- 不要拷教程里的行末 `\`。
- **脚本路径必须写全。** 不要写成 `python .../xxx.py`，`...` 不是文件夹。
- 相对路径都从项目根算起，以 `.cursor/skills/playwright-e2e-builder/scripts/` 开头。

---

## 阶段 A — 画像

**1. 生成画像**

```powershell
python .cursor/skills/playwright-e2e-builder/scripts/profile_project.py --workspace . --emit .qa/profile.json --indent
```

成功时类似：`profile written: D:\Bear\Coding\TEST\Web-test-auto\ecommerce-simulation\.qa\profile.json`

**产出：** `.qa/profile.json`

**人工检查点：** 打开该文件，确认 `uiStack`、`screenRoots` 与项目一致。  
本仓库：`uiStack` = `static-html`，`screenRoots` = `["."]`。

**提示词：** 无（跑脚本即可）。

---

## 阶段 B — 蓝图

**1. 生成蓝图和定位健康**

```powershell
python .cursor/skills/playwright-e2e-builder/scripts/build_blueprint.py --workspace . --blueprint-out e2e-blueprint.json --locator-out locator-health.json --indent
```

成功时类似：`blueprint + locator health written under D:\Bear\Coding\TEST\Web-test-auto\ecommerce-simulation`

**产出：** 项目根的 `e2e-blueprint.json`、`locator-health.json`

**人工检查点：** 校对每个 screen 的 `urlPath`；若 `locator-health.json` 里 `healthIndex < 65`，先按该文件补 `data-qa`。  
本仓库当时 `healthIndex` = 78，不用补；`screens` 曾为空，需按 HTML 手补 6 个 `urlPath`。

**提示词：** 无（跑脚本 + 人校 URL）。

---

## 阶段 C — 落地（写测试代码）

C 主要靠 **提示词** 让 Agent 写 TypeScript，不是 python 脚本。

### 第一刀：从零生成 P0

**提示词（整段复制给 Agent）：**

```text
按 playwright-e2e-builder 为当前项目生成 qa/ui-automation 测试资产，
基于 e2e-blueprint.json，优先覆盖 P0 页面的 render 与关键 behavior。
```

**产出：** `playwright.ui.config.ts`、`package.json`、`qa/ui-automation/cases/`、`qa/ui-automation/screen-models/` 等。

### 第二刀：按评分卡补缺口（已有资产时）

**提示词（整段复制给 Agent）：**

```text
按 playwright-e2e-builder 为当前项目补齐 qa/ui-automation 测试资产，
基于 e2e-blueprint.json 与 quality-scorecard.json 的 gaps，
覆盖：发票 render；首页/分类/购物车/发票的 empty-grid。
不要重做已有 P0 主路径用例。
```

只写代码，不自动跑门禁（除非你明确说跑）。

### 本机安装与跑测（C 写完之后也可作 D 的第 1 步）

**1. 安装 npm 依赖（只需一次）**

```powershell
npm install
```

**2. 把 Chromium 装到 D 盘项目目录（不要裸跑 npx playwright install）**

```powershell
npm run qa:install-browser
```

浏览器目录：`d:\Bear\Coding\TEST\Web-test-auto\ecommerce-simulation\.playwright-browsers`

**3. 跑用例**

```powershell
npx playwright test -c playwright.ui.config.ts
```

等价：

```powershell
npm run qa:ui
```

**4. 要看见浏览器窗口时**

```powershell
npm run qa:ui:headed
```

**5. 打开上次跑测的 HTML 报告**

```powershell
npm run qa:ui:report
```

配置文件路径（给 `-c` 用的）是项目根的 `playwright.ui.config.ts`，不要写成 `.../playwright.ui.config.ts`。

---

## 阶段 D — 验收

**建议顺序：** 先跑测，再门禁，再分诊，再写 brief。三条都在项目根执行。

**1. 跑测**

```powershell
npx playwright test -c playwright.ui.config.ts
```

**2. 质量门禁（评分卡）**

```powershell
python .cursor/skills/playwright-e2e-builder/scripts/quality_gate.py --workspace . --blueprint e2e-blueprint.json --locator-health locator-health.json --case-root qa/ui-automation/cases --emit quality-scorecard.json --indent
```

成功时类似：`scorecard written: D:\Bear\Coding\TEST\Web-test-auto\ecommerce-simulation\quality-scorecard.json (composite=97)`

**3. 运行分诊**

```powershell
python .cursor/skills/playwright-e2e-builder/scripts/triage_runs.py --workspace . --run-json qa/ui-automation/artifacts/run-output.json --emit run-triage.json --indent
```

成功时类似：`triage written: D:\Bear\Coding\TEST\Web-test-auto\ecommerce-simulation\run-triage.json (0 broken cases)`

**产出：** 项目根的 `quality-scorecard.json`、`run-triage.json`

**跑红了才走修复循环（提示词示例）：**

```text
按 run-triage.json 的 bucket 修复失败用例，改 screen-model 或 spec，不要无理由 waitForTimeout。
修完后我会自己重跑测试和门禁。
```

循环：按 bucket 修 → 再执行上面的 **1 跑测** → 再执行 **2 门禁** → 更新 brief。  
`brokenCount: 0` 时不用修失败。

**补覆盖（不是命令，是再一刀 C）：** 用上面「第二刀」提示词。没有 `fill_gaps.py`。

**给人看的汇报（提示词）：**

```text
按 playwright-e2e-builder 模板写 qa/ui-automation/artifacts/stakeholder-brief.md，
填入当前 quality-scorecard.json 与 run-triage.json，面向产品/测试负责人。
```

---

## 对照

| 阶段 | 主要靠 | 典型产出 |
|------|--------|----------|
| A | 一条 python（路径写全） | `.qa/profile.json` |
| B | 一条 python（路径写全）+ 人校 URL | `e2e-blueprint.json`、`locator-health.json` |
| C | 提示词让 Agent 写 TS + 本机 npm/playwright | `qa/ui-automation/**` |
| D | 跑测 + 两条 python（路径写全）+ brief 提示词 | 评分卡、分诊、简报 |

---

## A→D 之后：拿不准改哪一层

不要重开四阶段。先对照蓝图，再决定改 B、修 model，还是加 `journeys/`。

提示词与字段清单：`qa-help/08-拿不准时如何与Agent交互.md`  
B 对、C 仍可能错：`qa-help/09-B对C错-跑测只执行model.md`
