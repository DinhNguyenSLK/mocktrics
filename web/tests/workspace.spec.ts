import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";

test("anonymous visitors return to sign in", async ({ page }) => {
  await page.goto("/questions");
  await expect(page).toHaveURL(/sign-in$/);
});

test("staff can browse, filter and search the public catalog", async ({
  page,
}) => {
  const [email, password] = readFileSync("../.runtime/admin.txt", "utf8")
    .trim()
    .split(/\r?\n/);
  await page.goto("/sign-in");
  await page.locator("[name=email]").fill(email);
  await page
    .locator("[name=password]")
    .fill(process.env.MOCKTRICS_TEST_PASSWORD || password);
  await page.locator("form button.primary").click();
  await expect(page.locator(".stats")).toContainText("203");
  await page.locator('a[href="/questions?role=frontend"]').click();
  await expect(page.getByLabel("Vị trí")).toHaveValue("frontend");
  await expect(page.locator(".list h2")).toHaveText("54 câu hỏi");
  await page.getByRole("button", { name: "Trang sau" }).click();
  await expect(page.locator(".pager")).toContainText("Trang 2");
  await page.getByLabel("Tìm câu hỏi").fill("innerHTML");
  await page.locator(".question").first().click();
  await expect(page.getByRole("dialog")).toContainText("Gợi ý hỏi sâu");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Xóa lọc" }).click();
  await page.getByLabel("Vị trí").selectOption("backend");
  await page.getByLabel("Cấp độ").selectOption("intern");
  await page.getByLabel("Tìm câu hỏi").fill("Docker");
  await page.getByLabel("Ngữ nghĩa").check();
  await page.getByRole("button", { name: "Tìm kiếm" }).click();
  await expect(page.locator(".question").first()).toContainText("Docker", {
    timeout: 180000,
  });
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await page.getByLabel("Mở menu").click();
  await page.getByRole("link", { name: "Quản lý Recruiter" }).click();
  await expect(
    page.getByRole("heading", { name: "Quản lý Recruiter" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Thêm Recruiter" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("button", { name: "Hủy" }).click();
  await page.getByLabel("Mở menu").click();
  await page.getByRole("button", { name: "Đăng xuất" }).click();
  await expect(page).toHaveURL(/sign-in$/);
});
