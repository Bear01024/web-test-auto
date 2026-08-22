import { expect, type Page } from '@playwright/test';

/** Screen model factory for 首页 (/index.html) */
export function homeScreen(page: Page) {
  return {
    async open() {
      await page.goto('/index.html');
      await expect(page.getByRole('heading', { name: 'Shop the Latest Collections' })).toBeVisible();
    },

    async shopNow() {
      await page.getByRole('link', { name: 'Shop Now' }).click();
    },

    async openMenCategory() {
      await page.getByRole('link', { name: /Shirts, pants/ }).click();
    },
  };
}
