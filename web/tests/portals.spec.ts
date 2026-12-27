import { test, expect } from "@playwright/test";

const COMPETENCIES = {
  "backend.api_design": "Thiết kế API",
  "backend.database_sql": "Database & SQL",
  "backend.communication": "Giao tiếp & Hành vi",
};

test("candidate portal exposes 3-group navigation, quick practice 2 tabs, CV/JD library and mistakes review", async ({
  page,
}) => {
  await page.route("**/api/practice/memory", (route) =>
    route.fulfill({
      json: { memory: { target_role: "backend", target_level: "junior" } },
    }),
  );
  await page.route("**/api/session", (route) =>
    route.fulfill({
      json: {
        id: "cand-1",
        name: "Nguyễn Minh",
        email: "minh@example.org",
        role: "candidate",
      },
    }),
  );
  await page.route("**/api/competencies", (route) =>
    route.fulfill({ json: COMPETENCIES }),
  );
  await page.route("**/api/quick-practice/topics", (route) =>
    route.fulfill({
      json: [
        {
          competency_id: "backend.api_design",
          role: "backend",
          name: "Thiết kế API",
          total_questions: 12,
          by_difficulty: { easy: 5, medium: 5, hard: 2 },
          by_type: { technical: 10, behavioral: 0, situational: 2 },
          topics: ["REST", "Idempotency"],
        },
      ],
    }),
  );
  await page.route("**/api/quick-practice/coding", (route) =>
    route.fulfill({
      json: {
        tasks: [
          {
            meta: {
              task_id: "ct-01",
              title: "Thêm phần tử vào danh sách",
              language: "python",
              entrypoint: "add_item",
              difficulty: "easy",
              est_minutes: 5,
              limits: { time_s_per_test: 10, memory_mb: 256 },
            },
            statement: "Viết hàm add_item(value, items=None).",
            starter: "def add_item(value, items=None):\n    return []\n",
            tests: [{ id: "s1", input: ["a"], expected: ["a"] }],
          },
        ],
        recent_attempts: [],
      },
    }),
  );
  await page.route("**/api/quick-practice/coding/ct-01/run", (route) =>
    route.fulfill({
      json: {
        results: {
          passed: 1,
          failed: 0,
          errors: 0,
          timeout: 0,
          runtime_ms: 28,
        },
        cases: [{ case_id: "s1", status: "passed" }],
        attempt: {
          attempt_id: "a1",
          task_id: "ct-01",
          task_title: "Thêm phần tử vào danh sách",
          language: "python",
          code: "def add_item(value, items=None):\n    return [value]",
          passed: 1,
          failed: 0,
          errors: 0,
          timeout: 0,
          runtime_ms: 28,
          failed_cases: [],
          created_at: 1766700000,
        },
      },
    }),
  );
  await page.route("**/api/profiles/roles", (route) =>
    route.fulfill({
      json: { backend: { enabled: true, description: "API", keywords: [] } },
    }),
  );
  await page.route("**/api/profiles/library", (route) =>
    route.fulfill({
      json: {
        cvs: [
          {
            cv_id: "cv1",
            title: "CV Backend 2026",
            filename: "cv-backend-2026.pdf",
            format: "pdf",
            size_bytes: 12480,
            has_file: true,
            content_text: "Python FastAPI PostgreSQL",
            char_count: 25,
            created_at: 1766700000,
            updated_at: 1766700000,
          },
        ],
        jobs: [
          {
            job_id: "j1",
            title: "Backend Intern",
            company: "TechCorp",
            role: "backend",
            target_level: "intern",
            filename: "backend-intern.txt",
            format: "txt",
            size_bytes: 48,
            has_file: true,
            jd_text: "FastAPI REST API & PostgreSQL indexing",
            created_at: 1766700000,
            updated_at: 1766700000,
          },
        ],
        retention_days: 90,
      },
    }),
  );
  await page.route("**/api/profiles/cvs/cv1/file", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/pdf",
      body: Buffer.from("%PDF-1.4\n%mock\n"),
    }),
  );
  await page.route("**/api/practice", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/practice/mistakes", (route) =>
    route.fulfill({
      json: {
        answer_mistakes: [
          {
            session_id: "s1",
            session_date: 1766700000,
            role: "backend",
            question_id: "q1",
            competency_id: "backend.api_design",
            competency_name: "Thiết kế API",
            question_text: "Giải thích Idempotency trong REST API?",
            score: 2.0,
            missing_signals: ["Nêu Idempotency-Key header"],
            sample_answer: "Sử dụng Idempotency-Key lưu trên Redis.",
          },
        ],
        coding_mistakes: [
          {
            source: "drill",
            session_id: null,
            task_id: "ct-01",
            task_title: "Thêm phần tử vào danh sách",
            language: "python",
            passed: 1,
            failed: 1,
            errors: 0,
            timeout: 0,
            failed_cases: ["s2"],
            code: "def add_item(v, items=[]): return items",
            created_at: 1766700000,
          },
        ],
      },
    }),
  );

  await page.goto("/quick-practice");
  const nav = page.locator("aside nav");
  await expect(nav).toContainText("Tổng quan");
  await expect(nav).toContainText("Luyện tập");
  await expect(nav).toContainText("Hồ sơ & Phân tích");
  await expect(nav.getByRole("link")).toHaveCount(5);

  await expect(page.getByLabel("Cấp bậc")).toHaveValue("junior");
  await expect(page.getByText("12 câu khả dụng")).toBeVisible();
  await page.getByRole("tab", { name: "Luyện Code (IDE)" }).click();
  await expect(page.getByText("Sample Test Cases (1)")).toBeVisible();
  await page.getByRole("button", { name: "Chạy Sample Tests" }).click();
  await expect(page.getByText(/1 đạt · 0 sai/)).toBeVisible();

  await nav.getByRole("link", { name: "Hồ sơ & Mục tiêu" }).click();
  await page.getByRole("tab", { name: /Kho CV & JD/ }).click();
  const profileTabs = page.getByRole("tablist", { name: "Mục hồ sơ" });
  await expect(profileTabs.getByRole("tab")).toHaveCount(2);
  await expect(page.getByText(/Lưu JD & Chấm độ khớp/)).toHaveCount(0);
  await expect(page.getByText(/Độ khớp:/)).toHaveCount(0);

  await page.getByRole("button", { name: "Xem PDF" }).click();
  const viewer = page.locator("dialog.vault-viewer-dialog");
  await expect(viewer).toBeVisible();
  await expect(viewer.locator("iframe.vault-pdf-frame")).toBeVisible();
  await viewer.getByRole("button", { name: "Đóng trình xem" }).click();

  await page.getByRole("button", { name: "Xem JD" }).click();
  await expect(viewer).toBeVisible();
  await expect(
    viewer.getByText("FastAPI REST API & PostgreSQL indexing"),
  ).toBeVisible();
  await viewer.getByRole("button", { name: "Đóng trình xem" }).click();

  await nav.getByRole("link", { name: "Lịch sử & Báo cáo" }).click();
  await page.getByRole("tab", { name: "Lỗi cần ôn lại" }).click();
  await expect(
    page.getByText("Giải thích Idempotency trong REST API?"),
  ).toBeVisible();
  await expect(page.getByText("Test case trượt: s2")).toBeVisible();
});

test("admin portal exposes 4 dedicated sections with coding verify, agent policy and operations monitoring", async ({
  page,
}) => {
  await page.route("**/api/session", (route) =>
    route.fulfill({
      json: {
        id: "admin-1",
        name: "System Admin",
        email: "admin@example.org",
        role: "admin",
      },
    }),
  );
  await page.route("**/api/questions", (route) =>
    route.fulfill({ json: { questions: [], competencies: COMPETENCIES } }),
  );
  await page.route("**/api/admin/operations", (route) =>
    route.fulfill({
      json: {
        total_sessions: 14,
        completed_sessions: 12,
        active_sessions: 2,
        graded_sessions: 10,
        average_score: 3.8,
        score_distribution: { "1": 0, "2": 1, "3": 3, "4": 4, "5": 2 },
        llm_calls: 42,
        llm_error_calls: 1,
        prompt_tokens: 18500,
        completion_tokens: 6200,
        total_cost_usd: 0.0421,
        avg_llm_latency_ms: 820,
        sandbox_runs: 19,
        sandbox_errors: 0,
        avg_sandbox_latency_ms: 145,
        p95_sandbox_latency_ms: 310,
        open_reports: 1,
        daily_usage: [
          {
            date: "2026-12-26",
            llm_calls: 12,
            total_tokens: 8000,
            cost_usd: 0.014,
            sandbox_runs: 6,
            avg_sandbox_ms: 140,
          },
        ],
        recent_sessions: [
          {
            session_id: "s1",
            role: "backend",
            level: "junior",
            status: "ended",
            duration_min: 30,
            turns_count: 8,
            average_score: 4.1,
            created_at: 1766700000,
          },
        ],
        reports: [
          {
            report_id: "r1",
            reporter_email: "minh@example.org",
            target_type: "question",
            target_id: "BE-API-01",
            category: "unclear_prompt",
            description: "Thiếu ngữ cảnh throughput.",
            status: "open",
            admin_note: "",
            created_at: 1766700000,
            resolved_at: null,
          },
        ],
      },
    }),
  );
  await page.route("**/api/admin/coding-tasks", (route) =>
    route.fulfill({
      json: [
        {
          task_id: "ct-01",
          title: "Thêm phần tử vào danh sách",
          language: "python",
          entrypoint: "add_item",
          difficulty: "easy",
          est_minutes: 5,
          statement: "Viết hàm add_item.",
          starter_code: "def add_item(v, items=None):\n    pass\n",
          driver_code: "# runner",
          public_tests: [{ id: "s1", input: ["a"], expected: ["a"] }],
          hidden_tests: [
            { id: "h1", category: "edge", input: ["b"], expected: ["b"] },
          ],
          reference_solution:
            "def add_item(v, items=None):\n    items = [] if items is None else items\n    items.append(v)\n    return items\n",
          discussion_prompts: ["Phân tích độ phức tạp"],
          published: true,
          verified_at: null,
          is_custom: false,
        },
      ],
    }),
  );
  await page.route("**/api/admin/coding-tasks/ct-01/verify", (route) =>
    route.fulfill({
      json: {
        task_id: "ct-01",
        verified: true,
        public: { passed: 1, failed: 0, errors: 0, timeout: 0, runtime_ms: 21 },
        hidden: { passed: 1, failed: 0, errors: 0, timeout: 0, runtime_ms: 24 },
        runtime_ms: 45,
        verified_at: 1766700500,
      },
    }),
  );
  let policy = {
    intern: {
      level: "intern",
      easy_ratio: 50,
      medium_ratio: 40,
      hard_ratio: 10,
      default_duration_min: 30,
      max_duration_min: 90,
      max_follow_ups: 2,
      hint_threshold: 1,
      coding_budget_min: 5,
    },
    junior: {
      level: "junior",
      easy_ratio: 20,
      medium_ratio: 50,
      hard_ratio: 30,
      default_duration_min: 45,
      max_duration_min: 120,
      max_follow_ups: 2,
      hint_threshold: 1,
      coding_budget_min: 10,
    },
    updated_at: null as number | null,
  };
  await page.route("**/api/admin/agent-policy", (route) => {
    if (route.request().method() === "PUT") {
      policy = { ...route.request().postDataJSON(), updated_at: 1766700600 };
    }
    return route.fulfill({ json: policy });
  });

  await page.goto("/admin/operations");
  const nav = page.locator("aside nav");
  await expect(nav.getByRole("link")).toHaveCount(4);
  await expect(page.getByText("3.8 / 5")).toBeVisible();
  await expect(page.getByText("145 ms")).toBeVisible();

  await page.getByRole("tab", { name: /Báo lỗi đề/ }).click();
  await expect(page.getByText("Thiếu ngữ cảnh throughput.")).toBeVisible();

  await nav.getByRole("link", { name: "Kho bài Coding & Sandbox" }).click();
  await page.getByRole("button", { name: "Verify Reference Solution" }).click();
  await expect(page.getByText(/Verify ĐẠT/)).toBeVisible();

  await nav.getByRole("link", { name: "Cấu hình Interview Agent" }).click();
  await page.getByLabel("Chính sách Intern Số lượt hỏi xoáy tối đa").fill("3");
  await page.getByRole("button", { name: "Lưu chính sách Agent" }).click();
  await expect(
    page.getByText(/Đã lưu chính sách Interview Agent/),
  ).toBeVisible();
});
