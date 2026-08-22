import { expect, type Page } from '@playwright/test';

/** Screen model factory for 分类列表 (/category.html) */
export function categoryScreen(page: Page) {
  return {
    async open(type?: string) {
      const path = type ? `/category.html?type=${type}` : '/category.html';
      await page.goto(path);
      await expect(page.locator('.sectiontitle')).not.toHaveText('Loading...');
    },

    productCards() {
      return page.locator('.grid a.catcard');
    },

    async openFirstProduct() {
      await page.locator('.grid a.catcard').first().click();
    },
  };
}
