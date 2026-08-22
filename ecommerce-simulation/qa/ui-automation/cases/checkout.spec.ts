import { test, expect } from '@playwright/test';
import { checkoutScreen } from '../screen-models/checkout';

test.describe('结算 checkout /checkout.html', () => {
  test('R01 首屏渲染', async ({ page }) => {
    const screen = checkoutScreen(page);
    await test.step('打开页面', () => screen.open());
    await test.step('校验路由', () => expect(page).toHaveURL(/\/checkout\.html/));
  });

  test('B02 提交订单 Place Order', async ({ page }) => {
    const screen = checkoutScreen(page);
    await screen.openWithItems();
    await test.step('填写必填收货信息', () => screen.fillRequired());
    await test.step('点击 Place Order', () => screen.placeOrder());
    await expect(page.getByRole('heading', { name: 'Thank you for your order!' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Open Invoice' })).toBeVisible();
  });
});
