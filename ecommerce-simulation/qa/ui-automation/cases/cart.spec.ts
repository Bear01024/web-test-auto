import { test, expect } from '@playwright/test';
import { cartScreen } from '../screen-models/cart';

test.describe('购物车 cart /cart.html', () => {
  test('R01 首屏渲染', async ({ page }) => {
    const screen = cartScreen(page);
    await test.step('打开页面', () => screen.open());
    await test.step('校验路由', () => expect(page).toHaveURL(/\/cart\.html/));
  });

  test('B02 有商品时进入结算', async ({ page }) => {
    const screen = cartScreen(page);
    await screen.openWithItems();
    await expect(page.getByRole('heading', { name: "Men's Hoodie" })).toBeVisible();
    await test.step('点击 Checkout', () => screen.checkout());
    await expect(page).toHaveURL(/\/checkout\.html/);
  });

  test('empty-grid 空车提示继续购物', async ({ page }) => {
    const screen = cartScreen(page);
    await screen.open();
    await expect(page.getByRole('heading', { name: 'Your cart is empty' })).toBeVisible();
    await expect(page.getByRole('link', { name: 'Continue shopping' })).toBeVisible();
  });
});
