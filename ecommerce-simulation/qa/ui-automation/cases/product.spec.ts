import { test, expect } from '@playwright/test';
import { productScreen } from '../screen-models/product';

test.describe('商品详情 product /product.html', () => {
  test('R01 有效 id 渲染详情', async ({ page }) => {
    const screen = productScreen(page);
    await test.step('打开页面', () => screen.open(1));
    await test.step('校验路由', () => expect(page).toHaveURL(/\/product\.html\?id=1/));
    await expect(page.locator('.product-title')).toHaveText("Men's Hoodie");
    await expect(page.getByRole('button', { name: 'Add to Cart' })).toBeVisible();
  });

  test('B02 加入购物车 Add to Cart', async ({ page }) => {
    const screen = productScreen(page);
    await screen.open(1);
    await test.step('点击 Add to Cart 创建购物车记录', () => screen.addToCart());
    await page.goto('/cart.html');
    await expect(page.getByRole('heading', { name: "Men's Hoodie" })).toBeVisible();
  });
});
