from playwright.sync_api import Page


class InventoryPage:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.title = page.locator('[data-test="title"]')
        self.cart_badge = page.locator('[data-test="shopping-cart-badge"]')
        self.cart_link = page.locator('[data-test="shopping-cart-link"]')
        self.backpack_add_button = page.locator(
            '[data-test="add-to-cart-sauce-labs-backpack"]'
        )
        self.bike_light_add_button = page.locator(
            '[data-test="add-to-cart-sauce-labs-bike-light"]'
        )

    def add_backpack_and_bike_light(self) -> None:
        self.backpack_add_button.click()
        self.bike_light_add_button.click()

    def open_cart(self) -> None:
        self.cart_link.click()
