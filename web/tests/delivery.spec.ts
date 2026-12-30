import { randomUUID } from "node:crypto";
import { test, expect } from "@playwright/test";

test("candidate registers, practices, grades and reopens the result", async ({
  page,
}) => {
  const origin = process.env.MOCKTRICS_E2E_ORIGIN;
  test.skip(!origin, "Run through the isolated pytest fixture");
  await page.goto(origin + "/sign-in");
  await page.getByRole("link", { name: "Đăng ký" }).click();
  await expect(page).toHaveURL(/\/register$/);
  await page.locator("[name=name]").fill("Practice Candidate");
  await page.locator("[name=email]").fill("candidate@example.org");
  await page.locator("[name=password]").fill(randomUUID());
  await page.locator("form button.primary").click();
  await expect(page).toHaveURL(/\/practice$/);
  await expect(page.locator('a[href="/questions"]')).toHaveCount(0);

  await page.getByRole("button", { name: "Theo vị trí" }).click();
  await page.locator('select[name="role"]').selectOption("backend");
  await page.getByLabel("Cấp độ").selectOption("intern");
  await page.getByLabel("Thời lượng (phút)").fill("20");
  await page.getByRole("checkbox").check();
  const started = page.waitForResponse("**/api/practice/start");
  await page.getByRole("button", { name: "Bắt đầu phỏng vấn" }).click();
  const response = await started;
  expect(response.ok()).toBeTruthy();
  const { session_id } = await response.json();
  expect(session_id).toBeTruthy();

  for (let turn = 1; turn <= 3; turn++) {
    await page.getByLabel("Câu trả lời").fill("cache");
    const submitted = page.waitForResponse(
      "**/api/interviews/" + session_id + "/answers",
    );
    await page.getByRole("button", { name: "Gửi câu trả lời" }).click();
    const answer = await submitted;
    expect(answer.ok()).toBeTruthy();
    expect(answer.request().postDataJSON().turn).toBe(turn);
  }
  const graded = page.waitForResponse(
    "**/api/interviews/" + session_id + "/grading",
  );
  await page.getByRole("button", { name: "Chấm theo rubric" }).click();
  expect((await graded).ok()).toBeTruthy();
  const feedback = page.getByText("Kết quả luyện tập", { exact: true });
  await expect(feedback).toBeVisible();
  await expect(page.getByText("Một giám khảo", { exact: true })).toBeVisible();
  await page.getByText("Xem câu trả lời lượt 1", { exact: true }).click();
  await expect(page.locator("details[open]")).toContainText("cache");
  await page.locator('a[href="/history"]').first().click();
  await expect(page).toHaveURL(/\/history$/);
  await expect(page.getByText("1/1 năng lực có điểm")).toBeVisible();
  const reopened = page.waitForResponse(
    "**/api/practice/" + session_id + "/feedback",
  );
  await page.getByText("Xem kết quả", { exact: true }).click();
  expect((await reopened).ok()).toBeTruthy();
  await expect(feedback).toBeVisible();
});
