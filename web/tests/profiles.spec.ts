import { test, expect } from "@playwright/test";

test("candidates clarify a missing level before analysis and clear the result", async ({
  page,
}) => {
  await page.route("**/api/session", (route) =>
    route.fulfill({
      json: {
        id: "demo",
        role: "candidate",
        name: "Candidate",
        email: "candidate@example.org",
      },
    }),
  );
  await page.route("**/api/competencies", (route) =>
    route.fulfill({
      json: { "backend.api_design": "API design" },
    }),
  );
  await page.route("**/api/profiles/target", (route) =>
    route.fulfill({
      json: {
        role: "backend",
        target_level: route.request().postDataJSON().target_level,
      },
    }),
  );
  await page.goto("/profiles");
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
  await page.locator("#cv").setInputFiles({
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
