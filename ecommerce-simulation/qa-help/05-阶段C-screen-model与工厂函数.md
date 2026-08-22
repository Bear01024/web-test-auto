# 05 阶段 C：如何跑测、screen-model 与工厂函数

本文整理自阶段 C 落地之后的问答。针对仓库 `ecommerce-simulation`。

---

## 问：`cd ...` 和 `npm run qa:ui` 是什么意思？

**答：** 两步：先进项目根，再跑 UI 测试。

`cd d:\Bear\Coding\TEST\Web-test-auto\ecommerce-simulation`  
换当前目录到电商项目（和 `index.html`、`package.json` 同级）。

`npm run qa:ui` 执行 `package.json` 里的脚本，实际是：

```text
playwright test -c playwright.ui.config.ts
```

按这份配置跑 `qa/ui-automation/cases/` 里的 spec。配置会起本地静态站，再开 Chromium 点页面。

---

## 问：为什么没看到自动在点的前端窗口？

**答：** 默认无头模式（headless），浏览器在后台跑，只在终端显示 `ok` / 失败。

要看见画面：

```powershell
npm run qa:ui:headed
```

即 `playwright test ... --headed`。失败截图在 `test-results/`。

---

## 问：`npm run qa:ui:report` 在 C 阶段产出什么？

**答：** 这条命令 **不产出新文件**，只打开已经生成的 HTML 报告。

| 命令 | 干什么 |
|------|--------|
| 阶段 C 写代码 | spec、screen-model、配置 |
| `npm run qa:ui` | 跑测，这时才写出报告 |
| `npm run qa:ui:report` | 打开 `qa/ui-automation/artifacts/html-report` |

跑测还会写 `run-output.json`，给阶段 D 的 `triage_runs.py` 用。没跑过 `qa:ui` 就没有可看的报告。

阶段 C 的资产主要是测试代码；HTML 报告是跑测副作用。

---

## 问：screen-model 是什么？配置是什么？为什么会下载？

**答：** 剧本（spec）负责断言，遥控器（model）负责操作，配置告诉 Playwright 怎么跑。下载的是真浏览器。

**screen-model：** `qa/ui-automation/screen-models/*.ts`，把「怎么打开、怎么点」收成函数。spec 写成功/失败，model 写操作。Skill 用工厂函数，如 `cartScreen(page)`。

**配置：** 主要是 `playwright.ui.config.ts`。测哪些文件、哪个浏览器、站点地址、怎么起静态站、报告放哪。`-c` 就是指定这份配置。

**下载：** 第一次 `npm install` / `npx playwright install chromium` 会拉 `@playwright/test` 包，以及一台 **Chrome for Testing**（约一两百 MB）。平时的 Chrome 默认不用。下完缓存后一般不用再下。无头模式也会用这份 Chromium。

---

## 问：工厂函数是什么？和 Class Page Object 有什么差别？

**答：** 工厂函数 = 普通函数，调用后 **返回一套操作方法**（遥控器），不是 `new` 一个类。

```ts
export function cartScreen(page: Page) {
  return { open() { ... }, checkout() { ... } };
}
const screen = cartScreen(page);
await screen.open();
```

Page Object 是「把某页操作收进一个模块」这种思路。可以用类实现，也可以用工厂。本 Skill 规定用工厂。

| | 工厂函数 | Class Page Object |
|--|----------|-------------------|
| 定义 | `function cartScreen(page) { return { open, checkout } }` | `class CartPage { constructor(page) {} open() {} }` |
| 使用 | `cartScreen(page)` | `new CartPage(page)` |

功能几乎一样：操作在 model，断言在 spec。差别主要是语法。

不是「工厂类」那种 `Factory.create()`。就是一个函数当工厂：原料 `page`，成品遥控器。

---

## 问：工厂函数就是在函数里生成选择器吗？

**答：** 不完全是。工厂生成的是 **操作方法**（`open`、`checkout`）。选择器是方法 **里面** 找按钮的方式，不是工厂的产品。

`cartScreen(page)` 返回 `{ open, checkout }`；`checkout` 内部才有 `getByRole('button', { name: 'Checkout' })`。

---

## 问：返回一个集合，为什么还能 `.` 调用？

**答：** 返回的是 **对象** `{ open, checkout }`，不是数组。对象用点取名字：

```js
screen.open      // 取出这个函数
screen.open()    // 取出来再执行（() 才是调用）
```

和 `user.hi()` 一样。数组才是 `screen[0]`。`await` 是等异步操作做完。

---

## 问：「每个测试复制一遍选择器」长什么样？

**答：** 每条测试自己再写一遍怎么找按钮，不走 `screen.checkout()`。

```ts
await page.getByRole('button', { name: 'Checkout' }).click();  // spec A
await page.getByRole('button', { name: 'Checkout' }).click();  // spec B
await page.getByRole('button', { name: 'Checkout' }).click();  // 旅程
```

同一句出现三次，文案一改要改三处。有 model 后 spec 只写 `await screen.checkout()`，选择器只在 `cart.ts` 里一份。

（可选）model **内部** 也可以先赋值再点：`const checkoutBtn = page.getByRole(...)`，那是少重复，和「spec 里复制选择器」不是一回事。

---

## 问：`.ts` 是专门存工厂函数的吗？是 Python 吗？

**答：** `.ts` 是 **TypeScript**，不是 Python。什么都能写，不是工厂专用后缀。

| 文件 | 内容 |
|------|------|
| `screen-models/*.ts` | 工厂函数 |
| `cases/*.spec.ts` | 测试用例 |
| `support/cart.ts` | 帮手（塞 localStorage） |
| `playwright.ui.config.ts` | 配置 |

本项目分工：

- **Python（`.py`）**：阶段 A/B/D 扫描、打分
- **TypeScript（`.ts`）**：阶段 C 开浏览器点页面（Playwright 默认）

---

## 问：还是没懂工厂函数？每页操作都一样吗？谁决定按哪些键？

**答：** `cartScreen(page)` = 给当前标签做一个 **购物车页遥控器**。不是新语法，就是函数返回带方法的对象。

每页操作 **不一样**。一样的只是套路（每页一个工厂，通常有 `open`）。键按蓝图/控件来：

| 工厂 | 键 |
|------|-----|
| `homeScreen` | `open`、`shopNow`、`openMenCategory` |
| `cartScreen` | `open`、`openWithItems`、`checkout` |
| `checkoutScreen` | `open`、`fillRequired`、`placeOrder` |

工厂作者决定 **有哪些键**；写 spec 的人决定 **这条测试按哪些、按什么顺序**。工厂不会自动跑完全部操作。

```ts
const screen = cartScreen(page);  // 只拿到遥控器
await screen.open();              // 你选择打开
await screen.checkout();          // 你选择结算
```

这里的「用户」是写测试的人，不是顾客。

---

## 问：`cartScreen` 只针对购物车吗？那还有复用性吗？

**答：** 对，`cartScreen` 只服务 `/cart.html`。各页各有工厂：`homeScreen`、`categoryScreen`、`productScreen`、`cartScreen`、`checkoutScreen`。

复用的是 **同一页被很多条测试用**，不是一只遥控器打遍全站。

购物车 R01、B02、P0 旅程都会 `cartScreen(page)` 再 `checkout()`。按钮怎么找只写在 `cart.ts` 一次，三处一起受益。

- 页和页：不共用 `cartScreen`
- 同一页的多条用例/旅程：共用这页工厂

跨页复用的是套路（每页一个工厂），不是同一个函数。
