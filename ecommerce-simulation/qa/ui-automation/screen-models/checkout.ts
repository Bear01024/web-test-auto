import { expect, type Page } from '@playwright/test';
import { seedCart } from '../support/cart';

/** Screen model factory for 结算 (/checkout.html) */
export function checkoutScreen(page: Page) {
  return {
    async open() {
      await page.goto('/checkout.html');
      await expect(page.getByRole('heading', { name: 'Shipping & Payment' })).toBeVisible();
    },

    async openWithItems() {
      await seedCart(page);
      await this.open();
      await expect(page.getByRole('button', { name: 'Place Order' })).toBeEnabled();
    },

    async fillRequired(name = 'Everet Tester', address = '1 Demo Street, Test City') {
      await page.getByLabel('Full name').fill(name);
      await page.getByLabel('Address').fill(address);
    },

    async placeOrder() {
      await page.getByRole('button', { name: 'Place Order' }).click();
    },
  };
}
