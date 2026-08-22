import { expect, type Page } from '@playwright/test';
import { SAMPLE_ORDER_ID, seedOrder } from '../support/order';

/** Screen model factory for 发票 (/invoice.html) */
export function invoiceScreen(page: Page) {
  return {
    async open(orderId?: string) {
      const path = orderId ? `/invoice.html?order=${orderId}` : '/invoice.html';
      await page.goto(path);
    },

    async openWithOrder() {
      await seedOrder(page);
      await this.open(SAMPLE_ORDER_ID);
      await expect(page.getByText(SAMPLE_ORDER_ID)).toBeVisible();
    },

    async openMissing() {
      await this.open();
      await expect(page.getByText('Invoice not found.')).toBeVisible();
    },
  };
}
