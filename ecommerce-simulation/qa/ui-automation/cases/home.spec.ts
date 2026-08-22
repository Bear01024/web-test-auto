import { test, expect } from '@playwright/test';
import { homeScreen } from '../screen-models/home';

test.describe('首页 home /index.html', () => {
  test('R01 首屏渲染', async ({ page }) => {
    const screen = homeScreen(page);
    await test.step('打开页面', () => screen.open());
    await test.step('校验路由', () => expect(page).toHaveURL(/\/index\.html/));
  });

  test('R02 导航与分类入口可见', async ({ page }) => {
    const screen = homeScreen(page);
    await screen.open();
    await expect(page.getByRole('link', { name: 'Shop Now' })).toBeVisible();
    await expect(page.getByRole('link', { name: /Shirts, pants/ })).toBeVisible();
  });

  test('B01 点击分类卡片进入列表', async ({ page }) => {
    const screen = homeScreen(page);
    await screen.open();
    await test.step('点击 Men 分类卡片', () => screen.openMenCategory());
    await expect(page).toHaveURL(/\/category\.html\?type=men/);
  });

  test('empty-grid 分类网格非空（静态首页无 empty 列表）', async ({ page }) => {
    const screen = homeScreen(page);
    await screen.open();
    await expect(page.locator('.grid .catcard')).not.toHaveCount(0);
  });
});
