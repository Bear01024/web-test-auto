import type { Page } from '@playwright/test';
import { SAMPLE_CART_ITEM } from './cart';

export const SAMPLE_ORDER_ID = 'ORD-E2E-1';

export const SAMPLE_ORDER = {
  id: SAMPLE_ORDER_ID,
  createdAt: '2026-01-01T00:00:00.000Z',
  customer: {
    name: 'Everet Tester',
    email: 'everet@example.com',
    phone: '9876543210',
    address: '1 Demo Street, Test City',
  },
  items: [SAMPLE_CART_ITEM],
  subtotal: 2999,
  shipping: 50,
  tip: 0,
  total: 3049,
  payment: 'Cash on Delivery',
};

export async function seedOrder(page: Page, order = SAMPLE_ORDER) {
  await page.addInitScript((payload) => {
    localStorage.setItem('orders', JSON.stringify([payload]));
  }, order);
}
