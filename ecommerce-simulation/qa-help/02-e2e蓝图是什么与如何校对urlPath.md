# 02 e2e 蓝图是什么，以及如何校对 `urlPath`

阶段 B 检查点：人工校对 `e2e-blueprint.json` 里每个 screen 的 `urlPath`；若 `healthIndex < 65`，先按 `locator-health.json` 补 `data-qa`。

本文整理自一次实际问答，针对仓库 `ecommerce-simulation`。

---

## 问：蓝图是什么？检查点要校对 `urlPath`，`healthIndex < 65` 还要补 `data-qa`。

**答：** 蓝图就是「准备测什么」的清单。还不是测试代码，是阶段 B 扫出来的计划书：有哪些页面、地址是什么、能点什么、建议写哪些用例。

对应文件是项目根的 `e2e-blueprint.json`。可以想成装修图纸：后面写 Playwright 时按这张图施工。

### 里面通常有什么

每个 `screen`（一个页面）大致包括：

| 字段 | 人话 |
|------|------|
| `urlPath` | 浏览器里打开的路径，例如 `/cart.html` |
| `label` | 页面叫什么 |
| `widgets` | 按钮、链接、表单 |
| `journeys` | 跨页流程，例如加购 → 结算 |
| `candidateCases` | 建议写的用例草稿 |

检查点要人工校对 `urlPath`，是因为脚本是猜的。猜错了，后面的测试会去错地址。

对本仓库，真实路径应对上这些 HTML：

| 页面 | 应该接近的 `urlPath` |
|------|----------------------|
| 首页 | `/` 或 `/index.html` |
| 分类 | `/category.html` |
| 商品 | `/product.html` |
| 购物车 | `/cart.html` |
| 结算 | `/checkout.html` |
| 发票 | `/invoice.html` |

### 本仓库当时的蓝图

跑完脚本后打开是：

```json
{
  "meta": {
    "appName": "ecommerce-simulation",
    "uiStack": "unknown",
    "serverStack": null,
    "runner": "playwright"
  },
  "screens": []
}
```

**`screens` 是空的。** 脚本主要认 `src/pages`、React/Vue 那种文件，扫不到根目录的 `.html`，所以没列出任何页面。检查点要发现这一点：蓝图和项目不一致，需要按上面 6 个页面补上 `urlPath`（或改完再生成）。

### 和后半句检查点的关系

- **蓝图**（`e2e-blueprint.json`）：测哪些页、地址对不对
- **定位健康**（`locator-health.json`）：这些页上的按钮好不好点到

`healthIndex` 是 0–100 的分数。小于 65 说明很多元素没有稳定定位（如 `data-qa`），这时应先改页面再写用例。

当时这份 `locator-health.json` 的 `healthIndex` 是 **78**，大于 65，后半句「先补 data-qa」**当时不用做**。真正要处理的是：蓝图里一个 screen 都没有。

---

## 问：这句命令是什么意思？

```bash
python3 .cursor/skills/playwright-e2e-builder/scripts/build_blueprint.py \
  --workspace . \
  --blueprint-out e2e-blueprint.json \
  --locator-out locator-health.json \
  --indent
```

**答：** 这是阶段 B：生成测试蓝图。用 Python 跑 skill 里的脚本，扫当前项目，写出两份 JSON，还不写测试代码。

1. `e2e-blueprint.json`：有哪些页面、按钮、跳转、候选用例
2. `locator-health.json`：这些按钮/链接好不好定位

| 片段 | 意思 |
|------|------|
| `python3` | 用 Python 3 执行后面的脚本 |
| `.cursor/skills/.../build_blueprint.py` | 要跑的脚本 |
| `\` | Linux/mac 表示下一行还是同一条命令。Windows PowerShell 一般不用 |
| `--workspace .` | 扫描对象是当前目录 |
| `--blueprint-out e2e-blueprint.json` | 蓝图写到这个文件 |
| `--locator-out locator-health.json` | 定位健康报告写到这个文件 |
| `--indent` | JSON 带缩进，方便人读 |

必须在 **`ecommerce-simulation` 项目根** 执行（和 `index.html`、`.qa` 同级），因为 `--workspace .` 就是「我现在站的这个文件夹」。

---

## 问：`--blueprint-out` 和 `--locator-out` 是什么？

**答：** 这两个都是「结果存成哪个文件」，不是扫描开关。像 Word 里的「另存为」。

| 参数 | 产出文件 | 回答的问题 |
|------|----------|------------|
| `--blueprint-out` | `e2e-blueprint.json` | 测什么（页面、旅程、候选用例） |
| `--locator-out` | `locator-health.json` | 怎么点得到（定位稳不稳） |

注意是 `--locator-out`（中间一个 `-`），不是 `--locator--out`。

不写这两项时，脚本默认也是这两个文件名。

---

## 问：这是什么语法？Python 一直在调用参数？

**答：** 这不是 Python 语言语法，而是 **在终端里启动一个程序，并把参数递给它**。整行是 Shell 命令。

结构：

```text
python3   脚本路径   参数1   参数2   参数3 ...
 ↑         ↑         ↑
谁来跑    跑哪个文件  传给这个文件的开关
```

脚本用 `argparse` 读取这些开关。可以想成：

```text
build_blueprint(
  workspace=".",
  blueprint_out="e2e-blueprint.json",
  locator_out="locator-health.json",
  indent=True
)
```

只是在终端里用空格和 `--` 来传，而不是用括号。

---

## 问：为什么有很多 `--` 和 `-`？

**答：** 那些 `--` 和中间的 `-` 不是在一层层减，也不是套娃。只是选项的写法。

- `--` 开头 = 「这是开关名字」，避免和文件名搞混
- 名字中间的 `-` = 单词分隔，`--blueprint-out` 是 **一个** 选项名

四个开关，每个自己带 `--`：

| 你看到的 | 其实是 |
|----------|--------|
| `--workspace` | 开关 1：工作目录 |
| `--blueprint-out` | 开关 2：蓝图存哪 |
| `--locator-out` | 开关 3：定位报告存哪 |
| `--indent` | 开关 4：要缩进 |

`--indent` 没有值，表示打开该功能。`--workspace .` 里 `.` 才是值。

---

## 问：`--` 是命令行参数？

**答：** 对。`--` 开头的就是命令行参数（也叫选项 / 开关）。

- `--workspace`、`--indent` 叫长选项
- 后面的 `.`、`e2e-blueprint.json` 是这个选项的值
- `--indent` 没有值，本身表示「打开这个功能」

---

## 问：一个 Python 脚本为什么可以带两个不同参数、产出两个文件？

**答：** 可以。一个脚本、一次运行，完全可以收很多参数、写出很多文件。不是「调用了两个脚本」，而是同一个 `build_blueprint.py` 里做了两件事：

1. 扫项目得到蓝图 → `e2e-blueprint.json`
2. 再扫定位健康 → `locator-health.json`

所以要两个「另存为」参数。`--workspace .` 是两个出口共用的「扫哪个项目」。

---

## 问：这句命令写成 Windows 是什么？

**答：** PowerShell 写成一行，用 `python`（一般没有 `python3`）：

```powershell
cd d:\Bear\Coding\TEST\Web-test-auto\ecommerce-simulation

python .cursor/skills/playwright-e2e-builder/scripts/build_blueprint.py --workspace . --blueprint-out e2e-blueprint.json --locator-out locator-health.json --indent
```

不要拷 Linux 行末的 `\`。一定要换行时用反引号 `` ` ``。找不到 `python` 时可试 `py`。

---

## 问：为什么不把这两个文件放在 `.qa` 下？

**答：** 不是技术限制，是这个 Skill 自己定的默认位置。完全可以写到 `.qa` 里，作者没把默认值设成那样。

| 东西 | 默认放哪 | 角色 |
|------|----------|------|
| 画像 `profile.json` | `.qa/` | 给流程用的内部备忘 |
| 蓝图、定位健康 | 项目根 | 给人看、给人改的交付物 |
| 用例、报告 | `qa/ui-automation/` | 真正的测试代码和跑测产物 |

阶段 B 要先确认 `urlPath`、业务命名，所以蓝图默认摊在根目录。后面的 `quality_gate.py` 也默认读根目录这两个文件。

想放进 `.qa` 可以改 `--blueprint-out` / `--locator-out`，但门禁命令也要改成同一路径。跟教程时建议先用默认根目录。
