import { test, expect } from '@playwright/test';
import { categoryScreen } from '../screen-models/category';

test.describe('分类列表 category /category.html', () => {
  test('R01 首屏渲染', async ({ page }) => {
    const screen = categoryScreen(page);
    await test.step('打开页面', () => screen.open('men'));
    await test.step('校验路由', () => expect(page).toHaveURL(/\/category\.html/));
    await expect(page.locator('.sectiontitle')).toContainText('MEN');
  });

  test('B01 按 type 筛选列表', async ({ page }) => {
    const screen = categoryScreen(page);
    await screen.open('men');
    await expect(screen.productCards()).not.toHaveCount(0);
    await test.step('进入商品详情', () => screen.openFirstProduct());
    await expect(page).toHaveURL(/\/product\.html\?id=/);
  });

  test('empty-grid 未知 type 空列表', async ({ page }) => {
    const screen = categoryScreen(page);
    await screen.open('no-such-type');
    await expect(page.locator('.sectiontitle')).toContainText('NO-SUCH-TYPE');
    await expect(screen.productCards()).toHaveCount(0);
  });
});
