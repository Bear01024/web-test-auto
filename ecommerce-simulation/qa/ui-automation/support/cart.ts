import type { Page } from '@playwright/test';

/** Matches js/data.js id=1 — used to seed localStorage cart. */
export const SAMPLE_CART_ITEM = {
  id: 1,
  name: "Men's Hoodie",
  price: 2999,
  image: 'assets/img/1.jpg',
  qty: 1,
};

export async function seedCart(page: Page, items = [SAMPLE_CART_ITEM]) {
  await page.addInitScript((payload) => {
    localStorage.setItem('cart', JSON.stringify(payload));
  }, items);
}
