import { test, expect } from "@playwright/test";

test("admin edits the JD rules independently of interview policy", async ({
  page,
}) => {
  await page.route("**/api/session", (route) =>
    route.fulfill({
      json: {
        id: "admin",
        role: "admin",
        name: "Admin",
        email: "admin@example.org",
      },
    }),
  );
  await page.route("**/api/questions", (route) =>
    route.fulfill({
      json: { questions: [], competencies: {} },
    }),
  );
  await page.route("**/api/admin/agent-policy", (route) =>
    route.fulfill({ status: 503 }),
  );
  const rules = {
    backend: { enabled: true, description: "Server", keywords: ["API"] },
    frontend: { enabled: true, description: "UI", keywords: ["Vue"] },
  };
  await page.route("**/api/admin/profile-roles", (route) => {
    if (route.request().method() === "PUT") {
      Object.assign(rules, route.request().postDataJSON());
    }
    return route.fulfill({ json: rules });
  });
  await page.goto("/admin/agent");
  await page.getByLabel("Bật Frontend").uncheck();
  await page.locator('[name="backend-description"]').fill("Build services");
  await page.getByLabel("Từ khóa Backend").fill("Django\nC++");
  await page.getByRole("button", { name: "Lưu cấu hình vị trí" }).click();
  await expect(page.getByText("Đã lưu cấu hình vị trí.")).toBeVisible();
  expect(rules.frontend.enabled).toBe(false);
  expect(rules.backend).toEqual({
    enabled: true,
    description: "Build services",
    keywords: ["Django", "C++"],
  });
});

test("candidates must select an active role and level before uploading", async ({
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
  await page.route("**/api/profiles/library", (route) =>
    route.fulfill({ status: 404 }),
  );
  let inferences = 0;
  await page.route("**/api/profiles/target", (route) => {
    inferences++;
    return route.abort();
  });
  await page.route("**/api/profiles/roles", (route) =>
    route.fulfill({
      json: { backend: { description: "Build services", keywords: ["API"] } },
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
  await expect(page.locator("#jd")).toBeDisabled();
  await expect(page.locator("select[name=role] option")).toHaveText([
    "Chọn vị trí",
    "Backend",
  ]);
  await page.locator("select[name=role]").selectOption("backend");
  await expect(page.locator("#cv")).toBeDisabled();
  await page.locator("select[name=target_level]").selectOption("junior");
  await page.locator("#jd").fill("Build REST API");
  await page.locator("#cv").setInputFiles({
    name: "test.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("sample"),
  });
  await page.getByRole("button", { name: "Phân tích hồ sơ" }).click();
  expect(inferences).toBe(0);
  await expect(page.getByText("Cần hỏi sâu", { exact: true })).toBeVisible();
  await expect(page.getByText(/nội dung ẩn/)).toBeVisible();
  expect(calls).toBe(1);
  await page.getByRole("button", { name: "Phân tích hồ sơ khác" }).click();
  await expect(page.locator("#jd")).toHaveValue("");
});

test("candidates can pick saved CV and JD from vault for AI mock interview", async ({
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
      json: { "backend.api_design": "Thiết kế API" },
    }),
  );
  await page.route("**/api/profiles/roles", (route) =>
    route.fulfill({
      json: { backend: { description: "Build services", keywords: ["API"] } },
    }),
  );
  await page.route("**/api/profiles/library", (route) =>
    route.fulfill({
      json: {
        cvs: [
          {
            cv_id: "cv-saved-1",
            title: "CV Backend PDF",
            filename: "cv-backend.pdf",
            format: "pdf",
            size_bytes: 8420,
            has_file: true,
            content_text: "Built FastAPI services",
            char_count: 22,
            created_at: 1766700000,
            updated_at: 1766700000,
          },
        ],
        jobs: [
          {
            job_id: "job-saved-1",
            title: "Backend Junior",
            company: "TechCorp",
            role: "backend",
            target_level: "junior",
            filename: "backend-junior.txt",
            format: "txt",
            size_bytes: 40,
            has_file: true,
            jd_text: "Build scalable REST API with FastAPI",
            created_at: 1766700000,
            updated_at: 1766700000,
          },
        ],
        retention_days: 90,
      },
    }),
  );
  await page.route("**/api/practice/memory", (route) =>
    route.fulfill({ json: { memory: null, retention_days: 90 } }),
  );
  await page.route("**/api/practice/preview", (route) =>
    route.fulfill({
      json: {
        role: "backend",
        level: "junior",
        total_duration_min: 30,
        oral_duration_min: 30,
        total_questions: 4,
        can_start: true,
        memory_applied: false,
        memory_weak_competencies: [],
        sections: [
          {
            competency_id: "backend.api_design",
            name: "Thiết kế API",
            question_count: 4,
            time_budget_min: 30,
            gap_to_probe: true,
          },
        ],
        uncovered_competencies: [],
        warnings: [],
        coding: {
          enabled: false,
          difficulty: "easy",
          allocated_minutes: 0,
          eligible_count: 1,
          options: [{ difficulty: "easy", task_count: 1, default_minutes: 5 }],
        },
      },
    }),
  );

  let submittedPayload: Record<string, unknown> | null = null;
  await page.route("**/api/profiles", async (route) => {
    submittedPayload = route.request().postDataJSON();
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
        injection_detected: false,
      },
    });
  });

  await page.goto("/practice?mode=profile&job_id=job-saved-1&cv_id=cv-saved-1");
  await expect(page.locator("#jd")).toHaveValue(
    "Build scalable REST API with FastAPI",
  );
  await expect(page.locator("select[name=role]")).toHaveValue("backend");
  await expect(page.locator("select[name=target_level]")).toHaveValue("junior");
  await expect(
    page.locator(".vault-selected-chip").getByText("CV Backend PDF"),
  ).toBeVisible();

  await page.getByRole("button", { name: "Phân tích hồ sơ" }).click();
  expect(submittedPayload).toMatchObject({
    role: "backend",
    target_level: "junior",
    jd: "Build scalable REST API with FastAPI",
    cv_id: "cv-saved-1",
  });
  await expect(
    page.getByRole("button", { name: "Bắt đầu phỏng vấn" }),
  ).toBeVisible();
});
