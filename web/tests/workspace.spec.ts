import { test, expect } from "@playwright/test";

test("anonymous visitors return to sign in", async ({ page }) => {
  await page.route("**/api/session", (route) => route.fulfill({ status: 401 }));
  await page.goto("/practice");
  await expect(page).toHaveURL(/sign-in$/);
});

test("admins can search the catalog and inspect the question editor", async ({
  page,
}) => {
  const question = {
    question_id: "demo",
    role: "backend",
    competency_id: "backend.demo",
    type: "technical",
    difficulty: "easy",
    est_minutes: 3,
    text: "What is Docker?",
    follow_up_hints: ["Give an example."],
    version: 1,
    language: "vi",
  };
  const catalog = {
    questions: [question],
    competencies: { "backend.demo": "Containers" },
  };
  await page.route("**/api/session", (route) =>
    route.request().method() === "DELETE"
      ? route.fulfill({ status: 204 })
      : route.fulfill({
          json: {
            id: "demo",
            name: "Admin",
            email: "admin@example.org",
            role: "admin",
          },
        }),
  );
  await page.route("**/api/questions", (route) =>
    route.fulfill({ json: catalog }),
  );
  await page.route("**/api/questions/search", (route) =>
    route.fulfill({ json: ["demo"] }),
  );
  await page.route("**/api/admin/bank", (route) =>
    route.fulfill({
      json: {
        ...catalog,
        revision: 1,
        keys: {
          demo: {
            question_id: "demo",
            rubric_id: "rubric",
            rubric_version: "v1.0",
            expected_signals: [],
            common_mistakes: [],
          },
        },
        rubrics: {
          rubric: {
            rubric_id: "rubric",
            rubric_version: "v1.0",
            role: "backend",
            competency_id: "backend.demo",
          },
        },
      },
    }),
  );
  await page.goto("/questions");
  await expect(page.getByLabel("Cấp độ")).toHaveCount(0);
  const difficulty = page.getByRole("combobox", { name: "Độ khó" });
  await expect(difficulty.locator("option")).toHaveText([
    "Độ khó",
    "Dễ",
    "Trung bình",
    "Khó",
  ]);
  await difficulty.selectOption({ label: "Khó" });
  await expect(page.locator(".question")).toHaveCount(0);
  await difficulty.selectOption({ label: "Dễ" });
  await expect(page.locator(".question")).toContainText("Dễ");
  await page.getByLabel("Tìm câu hỏi").fill("Docker");
  await page.locator(".question").first().click();
  await expect(page.getByRole("dialog")).toContainText("Gợi ý hỏi sâu");
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Xóa lọc" }).click();
  await page.getByLabel("Vị trí").selectOption("backend");
  await page.getByLabel("Tìm câu hỏi").fill("Docker");
  await page.getByLabel("Ngữ nghĩa").check();
  const search = page.waitForRequest("**/api/questions/search");
  await page.getByRole("button", { name: "Tìm kiếm" }).click();
  const payload = (await search).postDataJSON();
  expect(payload).not.toHaveProperty("level");
  expect(payload).toMatchObject({
    role: "backend",
    query: "Docker",
  });
  await expect(page.locator(".question").first()).toContainText("Docker");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();
  await page
    .getByRole("button", { name: /^Sửa câu hỏi / })
    .first()
    .click();
  await expect(page.getByRole("dialog")).toContainText("Chỉnh sửa câu hỏi");
  await expect(page.getByLabel("Nội dung câu hỏi")).toHaveValue(question.text);
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Cấp độ")).toHaveCount(0);
  await expect(dialog.getByLabel("Độ khó").locator("option")).toHaveText([
    "Dễ",
    "Trung bình",
    "Khó",
  ]);
  await page.keyboard.press("Escape");
  await page.getByLabel("Mở menu").click();
  await page.getByRole("button", { name: "Tài khoản và cài đặt" }).click();
  await page.getByRole("menuitem", { name: "Đăng xuất" }).click();
  await expect(page).toHaveURL(/sign-in$/);
});

test("admin manages learners without access to practice", async ({ page }) => {
  const account = {
    id: "demo",
    name: "Demo",
    email: "demo@example.org",
    active: true,
    version: 1,
    created_at: "2026-01-01",
    last_login: null,
  };
  await page.route("**/api/session", (route) =>
    route.fulfill({ json: { ...account, role: "admin" } }),
  );
  await page.route("**/api/questions", (route) =>
    route.fulfill({ json: { questions: [], competencies: {} } }),
  );
  await page.route("**/api/admin/candidates", (route) =>
    route.fulfill({ json: [account] }),
  );
  await page.route("**/api/admin/candidates/demo", (route) => {
    Object.assign(account, route.request().postDataJSON());
    account.version++;
    return route.fulfill({ status: 204 });
  });
  await page.route("**/api/admin/operations", (route) =>
    route.fulfill({
      json: {
        total_sessions: 0,
        completed_sessions: 0,
        active_sessions: 0,
        graded_sessions: 0,
        average_score: null,
        score_distribution: { "1": 0, "2": 0, "3": 0, "4": 0, "5": 0 },
        llm_calls: 0,
        llm_error_calls: 0,
        prompt_tokens: 0,
        completion_tokens: 0,
        total_cost_usd: 0,
        avg_llm_latency_ms: 0,
        sandbox_runs: 0,
        sandbox_errors: 0,
        avg_sandbox_latency_ms: 0,
        p95_sandbox_latency_ms: 0,
        open_reports: 0,
        daily_usage: [],
        recent_sessions: [],
        reports: [],
      },
    }),
  );
  await page.goto("/history");
  await expect(page).toHaveURL(/admin\/operations$/);
  await expect(page.locator("nav")).not.toContainText("Phỏng vấn thử AI");
  await page.getByRole("tab", { name: "Tài khoản ứng viên" }).click();
  const search = page.getByLabel("Tìm người luyện tập");
  await search.fill("missing");
  await expect(page.getByText("Không tìm thấy tài khoản")).toBeVisible();
  await search.fill("EXAMPLE");
  await page.getByLabel("Đổi tên demo@example.org").click();
  await page.getByLabel("Họ và tên").fill("Updated");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Đổi tên" })
    .click();
  await expect(page.locator("tbody")).toContainText("Updated");
  for (const label of ["Khóa", "Mở khóa"]) {
    await page.getByLabel(label + " demo@example.org", { exact: true }).click();
    await page
      .getByRole("dialog")
      .getByRole("button", { name: label + " tài khoản" })
      .click();
    await expect(page.locator("tbody")).toContainText(
      label === "Khóa" ? "Đã khóa" : "Hoạt động",
    );
  }
});
