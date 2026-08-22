# 01 如何核对 `uiStack` 与 `screenRoots`

阶段 A 检查点：打开 `.qa/profile.json`，确认 `uiStack`、`screenRoots` 与项目一致。

本文整理自一次实际问答，针对仓库 `ecommerce-simulation`。脚本只是猜，这一步要人看。

---

## 问：检查点要打开 `.qa/profile.json`，确认 `uiStack`、`screenRoots` 与项目一致。我怎么检查？

**答：** 打开 `.qa/profile.json`，把这两个字段和仓库真实结构对照。不是再跑一遍脚本就完事。

当时文件里是：

```json
"uiStack": "unknown",
"hasPackageJson": false,
"screenRoots": []
```

对照本仓库，这两项都不一致，需要改。

### 1. 核对 `uiStack`

看项目有没有 `package.json`，依赖里有没有 React / Vue / Next 等。

本仓库：没有 `package.json`，页面是根目录静态 HTML + `js/` + `css/`（`index.html`、`cart.html` 等）。  
扫描器找不到框架依赖就会写成 `unknown`。

应改成能描述真实栈的值，例如 `"static-html"` 或 `"vanilla-html"`。

### 2. 核对 `screenRoots`

扫描器只认这些目录：`src/pages`、`src/views`、`src/screens`、`pages`、`views`、`app`。  
本仓库没有这些目录，所以是 `[]`。

真实页面在仓库根目录：

| 页面 | 文件 |
|------|------|
| 首页 | `index.html` |
| 分类 | `category.html` |
| 商品 | `product.html` |
| 购物车 | `cart.html` |
| 结算 | `checkout.html` |
| 发票 | `invoice.html` |

`screenRoots` 应写成 `["."]`（或约定的等价写法），表示页面就在项目根，而不是空数组。

### 3. 建议改成

```json
"uiStack": "static-html",
"screenRoots": ["."]
```

`hasPackageJson: false` 是对的，可以不动。

改完后再进阶段 B（`build_blueprint.py`）。蓝图会用 `uiStack` 和页面位置去扫 screen；这两项是空/`unknown` 时，后面的 screens / urlPath 很容易漏。

---

## 问：看不懂 `uiStack`。怎么知道 `package.json` 在哪里？有没有依赖 React / Vue / Next？真实栈的值又是什么？

**答：** `uiStack` 就是「这个网站前端用什么做的」这一句话。不是要猜一个神秘代号，而是看仓库长什么样。

这个项目里，答案已经能看出来：**没有 `package.json`，也没有 React / Vue / Next，真实栈是静态 HTML。**

### 1. `package.json` 在哪找

打开左侧文件树，看 **`ecommerce-simulation` 这一层**（和 `index.html` 同级），有没有一个叫 `package.json` 的文件。

也可以在 Cursor 里 `Ctrl+P`，输入 `package.json`。

这个仓库里 **没有这个文件**。文件树大致是：

```text
ecommerce-simulation/
  index.html
  cart.html
  checkout.html
  ...
  js/
  css/
  .qa/profile.json
```

没有 `package.json`，就说明它 **不是** 用 npm 装起来的 React / Vue / Next 项目。`profile.json` 里 `hasPackageJson: false` 就是这个意思。

### 2. 有 `package.json` 时，怎么看有没有 React / Vue / Next

打开它，找 `dependencies` 和 `devDependencies` 这两段，看包名：

| 看到的包名 | `uiStack` 写成 |
|------------|----------------|
| `"next"` | `nextjs` |
| `"vue"` / `"nuxt"` | `vue` / `nuxt` |
| `"react"` | `react` |
| `"@angular/core"` | `angular` |
| `"svelte"` | `sveltekit` |

例如会出现类似：

```json
"dependencies": {
  "react": "^18.2.0",
  "next": "^14.0.0"
}
```

这才叫「有 React / Next」。本仓库连这个文件都没有，所以 **没有这些依赖**。

### 3. 没有 `package.json`，真实栈怎么定

看页面文件本身。打开 `index.html`，开头是：

```html
<!DOCTYPE html>
<html lang="en">
...
    <link rel="stylesheet" href="css/style.css">
```

再配上同级的 `js/*.js`、`css/*.css`。这是浏览器直接打开的静态页面，没有 `src/App.tsx`、没有 `vite.config`、没有 `next.config`。

这种项目的真实栈就是：**静态 HTML + 原生 JS**。`uiStack` 可以写成：

- `static-html`（推荐，人一眼能看懂）
- 或脚本默认的 `unknown`（机器猜不到，但不够准确）

检查点要你「和项目一致」，所以应改成 `static-html`，不要留 `unknown`。

### 4. 一条判断路径

1. 根目录有没有 `package.json`？  
   **没有 → 再看有没有 `.html` 文件。** 有 → `static-html`。
2. 有 `package.json` → 打开看依赖表，按上面那张表填。
3. 依赖也看不出、源码却是 `.html` → 仍按静态 HTML 填。

`.qa/profile.json` 里 `uiStack: "unknown"` 是扫描器的占位，不是最终答案。对人来说，这个项目应写成 `"static-html"`。

---

## 本仓库结论（对照用）

| 字段 | 脚本猜的 | 与项目一致时应写成 | 原因 |
|------|----------|--------------------|------|
| `uiStack` | `unknown` | `static-html` | 无 `package.json`，根目录多页 HTML + `js/` + `css/` |
| `screenRoots` | `[]` | `["."]` | 没有 `src/pages` 等目录，页面就在项目根 |
| `hasPackageJson` | `false` | `false`（不用改） | 根目录确实没有 `package.json` |
