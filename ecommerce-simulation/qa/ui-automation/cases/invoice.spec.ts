import { test, expect } from '@playwright/test';
import { invoiceScreen } from '../screen-models/invoice';

test.describe('发票 invoice /invoice.html', () => {
  test('R01 有效 order 渲染发票', async ({ page }) => {
    const screen = invoiceScreen(page);
    await test.step('打开页面', () => screen.openWithOrder());
    await test.step('校验路由', () => expect(page).toHaveURL(/\/invoice\.html/));
    await expect(page.getByRole('button', { name: 'Back to Home' })).toBeVisible();
  });

  test('empty-grid 缺少 order 时发票空态', async ({ page }) => {
    const screen = invoiceScreen(page);
    await test.step('无订单打开 /invoice.html', () => screen.openMissing());
    await expect(page.getByText('Invoice not found.')).toBeVisible();
    await expect(page.locator('.items-table')).toHaveCount(0);
  });
});
