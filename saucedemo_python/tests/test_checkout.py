import os

from playwright.sync_api import Page, expect

from pages.cart_page import CartPage
from pages.checkout_page import CheckoutPage
from pages.inventory_page import InventoryPage
from pages.login_page import LoginPage


EXPECTED_PRODUCTS = ["Sauce Labs Backpack", "Sauce Labs Bike Light"]


def test_standard_user_can_checkout_two_products(page: Page) -> None:
    login_page = LoginPage(page)
    inventory_page = InventoryPage(page)
    cart_page = CartPage(page)
    checkout_page = CheckoutPage(page)

    login_page.open()
    login_page.login(
        os.getenv("SAUCE_USERNAME", "standard_user"),
        os.getenv("SAUCE_PASSWORD", "secret_sauce"),
    )
    expect(inventory_page.title).to_have_text("Products")

    inventory_page.add_backpack_and_bike_light()
    expect(inventory_page.cart_badge).to_have_text("2")
    inventory_page.open_cart()
    assert cart_page.item_names.all_text_contents() == EXPECTED_PRODUCTS

    cart_page.checkout()
    checkout_page.enter_customer_information("Test", "User", "10001")
    assert checkout_page.overview_item_names.all_text_contents() == EXPECTED_PRODUCTS
    expect(checkout_page.total).to_have_text("Total: $43.18")

    checkout_page.finish_order()
    expect(checkout_page.complete_header).to_have_text("Thank you for your order!")
    expect(checkout_page.complete_text).to_contain_text("Your order has been dispatched")
    expect(page).to_have_url("https://www.saucedemo.com/checkout-complete.html")
