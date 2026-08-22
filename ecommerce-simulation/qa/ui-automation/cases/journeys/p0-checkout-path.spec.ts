import { test, expect } from '@playwright/test';
import { homeScreen } from '../../screen-models/home';
import { categoryScreen } from '../../screen-models/category';
import { productScreen } from '../../screen-models/product';
import { cartScreen } from '../../screen-models/cart';
import { checkoutScreen } from '../../screen-models/checkout';

/**
 * P0 购买主路径。
 * 蓝图旅程：从首页进入分类 / 按品类浏览并进入商品 / 加购后去购物车 / 购物车去结算 / 下单后查看发票
 * sequence：访问 /index.html；点击 Shop Now 或分类卡片；访问 /category.html?type=men；
 * 访问 /product.html?id=有效id；点击 Add to Cart；购物车有商品；点击 Checkout；填写必填收货信息；点击 Place Order
 */
test.describe('journeys P0 checkout path', () => {
  test('浏览加购结算下单', async ({ page }) => {
    const home = homeScreen(page);
    const category = categoryScreen(page);
    const product = productScreen(page);
    const cart = cartScreen(page);
    const checkout = checkoutScreen(page);

    await test.step('从首页进入分类', async () => {
      await home.open();
      await home.openMenCategory();
      await expect(page).toHaveURL(/\/category\.html\?type=men/);
    });

    await test.step('按品类浏览并进入商品', async () => {
      await expect(category.productCards()).not.toHaveCount(0);
      await category.openFirstProduct();
      await expect(page).toHaveURL(/\/product\.html\?id=/);
    });

    await test.step('加购后去购物车', async () => {
      await product.addToCart();
      await page.goto('/cart.html');
      await expect(page.getByRole('heading', { name: "Men's Hoodie" })).toBeVisible();
    });

    await test.step('购物车去结算', async () => {
      await cart.checkout();
      await expect(page).toHaveURL(/\/checkout\.html/);
    });

    await test.step('下单后查看发票入口', async () => {
      await checkout.fillRequired();
      await checkout.placeOrder();
      await expect(page.getByRole('heading', { name: 'Thank you for your order!' })).toBeVisible();
      await expect(page.getByRole('button', { name: 'Open Invoice' })).toBeVisible();
    });
  });
});
