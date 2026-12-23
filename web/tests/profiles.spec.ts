import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";

test("staff clarify a missing level before analysis and clear the result", async ({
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
  await page.locator('a[href="/profiles"]').first().click();
  let calls = 0;
  await page.route("**/api/profiles", async (route) => {
    calls++;
    expect(route.request().postDataJSON()).toMatchObject({
      role: "backend",
      target_level: "junior",
    });
    await route.fulfill({
      json: {
        role: "backend",
        target_level: "junior",
        required_competencies: [
          {
            competency_id: "backend.api_design",
            weight: 1,
            source_quote_jd: "REST API",
          },
        ],
        evidence_in_cv: [],
        red_flags: [],
        warnings: [],
        redacted_fields: [],
        gaps_to_probe: ["backend.api_design"],
        injection_detected: true,
      },
    });
  });
  await page.getByLabel("Mô tả công việc").fill("Backend REST API");
  await page
    .locator("#cv")
    .setInputFiles({
      name: "test.pdf",
      mimeType: "application/pdf",
      buffer: Buffer.from("sample"),
    });
  await page.getByRole("button", { name: "Phân tích hồ sơ" }).click();
  await page.getByLabel("Cấp độ").selectOption("junior");
  expect(calls).toBe(0);
  await page.getByRole("button", { name: "Xác nhận và phân tích" }).click();
  await expect(page.getByText("Cần hỏi sâu", { exact: true })).toBeVisible();
  await expect(page.getByText(/nội dung ẩn/)).toBeVisible();
  expect(calls).toBe(1);
  await page.getByRole("button", { name: "Phân tích hồ sơ khác" }).click();
  await expect(page.locator("#jd")).toHaveValue("");
});
