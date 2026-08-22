import { expect, type Page } from '@playwright/test';
import { seedCart } from '../support/cart';

/** Screen model factory for 购物车 (/cart.html) */
export function cartScreen(page: Page) {
  return {
    async open() {
      await page.goto('/cart.html');
      await expect(page.getByRole('heading', { name: 'Thanks for shopping with us' })).toBeVisible();
    },

    async openWithItems() {
      await seedCart(page);
      await this.open();
      await expect(page.getByRole('button', { name: 'Checkout' })).toBeVisible();
    },

    async checkout() {
      await page.getByRole('button', { name: 'Checkout' }).click();
    },
  };
}
