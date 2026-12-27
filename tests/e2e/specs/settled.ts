import { expect, type Page } from "@playwright/test";

/**
 * Waits until every fetch a page makes for itself as it loads has landed in the document.
 *
 * `main` is visible before htmx fires a `load` trigger, so a page archived on that alone is
 * caught before or after its own fetch by luck, and Chromatic reports the difference as a change.
 */
export async function settled(page: Page): Promise<void> {
  // An element that fetches on load and names where the answer goes has nothing there until it
  // lands. Asked of the answer and not of the request, which may not have begun yet.
  await expect(
    page.locator('[hx-trigger="load"] .value:empty'),
    "a fetch the page makes on load never landed",
  ).toHaveCount(0);
  // And htmx marks both ends of a swap while it runs; an archive would keep those classes.
  await expect(
    page.locator(".htmx-request, .htmx-swapping, .htmx-settling, .htmx-added"),
    "an htmx swap never settled",
  ).toHaveCount(0);
}
