import { expect, type Page } from '@playwright/test';

/** Screen model factory for 商品详情 (/product.html) */
export function productScreen(page: Page) {
  return {
    async open(id: number) {
      await page.goto(`/product.html?id=${id}`);
      await expect(page.locator('.product-title')).toBeVisible();
      await expect(page.locator('.product-title')).not.toHaveText('Product Name');
    },

    async addToCart() {
      page.once('dialog', (dialog) => dialog.accept());
      await page.getByRole('button', { name: 'Add to Cart' }).click();
    },

    async buyNow() {
      await page.getByRole('button', { name: 'Buy Now' }).click();
    },
  };
}
