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

test("3-step CV/JD flow prepares in parallel, previews redacted CV, blocks unsupported role, warns on level mismatch, edits target, and splits missing vs weak evidence", async ({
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
      json: {
        "backend.api_design": "Thiết kế API",
        "frontend.component_design": "Thiết kế Component",
        "frontend.state_management": "Quản lý trạng thái",
      },
    }),
  );
  await page.route("**/api/profiles/library", (route) =>
    route.fulfill({ status: 404 }),
  );
  let goal: { target_role: string; target_level: string } | null = null;
  let saves = 0;
  await page.route("**/api/practice/memory", (route) => {
    if (route.request().method() === "PUT") {
      saves++;
      goal = route.request().postDataJSON();
    }
    return route.fulfill({ json: { memory: goal } });
  });

  const discardedIds: string[] = [];
  const patchedCvs: Array<{ id: string; redacted_cv: string }> = [];
  await page.route("**/api/profiles/prepare/**", (route) => {
    const method = route.request().method();
    const id = route.request().url().split("/").pop() ?? "";
    if (method === "DELETE") {
      discardedIds.push(id);
      return route.fulfill({ status: 204 });
    }
    if (method === "PATCH") {
      const body = route.request().postDataJSON();
      patchedCvs.push({ id, redacted_cv: body.redacted_cv });
      return route.fulfill({
        json: {
          prepare_id: id,
          redacted_cv_text: body.redacted_cv,
          redacted_fields: ["full_name", "email"],
          cv_injection_detected: false,
          cv_char_count: body.redacted_cv.length,
        },
      });
    }
    return route.continue();
  });

  await page.route("**/api/profiles/prepare", (route) => {
    const jd: string = route.request().postDataJSON().jd;
    if (jd.includes("Mobile")) {
      return route.fulfill({
        json: {
          prepare_id: null,
          target: {
            role: null,
            detected_role_label: "Mobile Developer",
            role_supported: false,
            role_reason:
              "JD thuộc vị trí Mobile Developer, nằm ngoài phạm vi hỗ trợ hiện tại (Backend Developer, Frontend Developer).",
            role_quote: "Mobile Flutter",
            level: "junior",
            detected_level_label: "Junior",
            level_source: "experience",
            level_mismatch: false,
            level_reason: "JD yêu cầu 1–2 năm kinh nghiệm.",
            level_quote: "1-2 năm kinh nghiệm",
            injection_detected: false,
            available_roles: ["backend", "frontend"],
          },
          redacted_cv_text: "Built Flutter apps. Contact: [EMAIL]",
          redacted_fields: ["email"],
          cv_injection_detected: false,
          cv_char_count: 37,
          cv_error: null,
        },
      });
    }
    if (jd.includes("Senior")) {
      return route.fulfill({
        json: {
          prepare_id: "prep-senior",
          target: {
            role: "backend",
            detected_role_label: "Backend Developer",
            role_supported: true,
            role_reason: "JD tập trung vào kiến trúc dịch vụ Backend.",
            role_quote: "Backend",
            level: null,
            detected_level_label: "Senior",
            level_source: "explicit",
            level_mismatch: true,
            level_reason:
              "JD ghi trực tiếp cấp độ Senior, vượt khung Intern/Junior hiện hỗ trợ.",
            level_quote: "Senior",
            injection_detected: false,
            available_roles: ["backend", "frontend"],
          },
          redacted_cv_text: "Built REST APIs. Contact: [EMAIL]",
          redacted_fields: ["email"],
          cv_injection_detected: false,
          cv_char_count: 34,
          cv_error: null,
        },
      });
    }
    return route.fulfill({
      json: {
        prepare_id: "prep-ok",
        target: {
          role: "backend",
          detected_role_label: "Backend Developer",
          role_supported: true,
          role_reason: "JD yêu cầu xây dựng REST API.",
          role_quote: "REST API",
          level: "junior",
          detected_level_label: "Junior",
          level_source: "experience",
          level_mismatch: false,
          level_reason: "JD yêu cầu 1–2 năm kinh nghiệm.",
          level_quote: "1-2 năm kinh nghiệm",
          injection_detected: false,
          available_roles: ["backend", "frontend"],
        },
        redacted_cv_text: "Xây dựng ứng dụng web. Liên hệ: [FULL_NAME] [EMAIL]",
        redacted_fields: ["full_name", "email"],
        cv_injection_detected: false,
        cv_char_count: 51,
        cv_error: null,
      },
    });
  });

  const submittedProfiles: Array<Record<string, unknown>> = [];
  await page.route("**/api/profiles", async (route) => {
    const body = route.request().postDataJSON();
    submittedProfiles.push(body);
    await route.fulfill({
      json: {
        role: body.role,
        target_level: body.target_level,
        required_competencies: [
          {
            competency_id: "frontend.component_design",
            weight: 0.75,
            importance: "must_have",
            source_quote_jd: "Component",
          },
          {
            competency_id: "frontend.state_management",
            weight: 0.25,
            importance: "nice_to_have",
            source_quote_jd: "State",
          },
        ],
        evidence_in_cv: [
          {
            competency_id: "frontend.component_design",
            quote: "Xây dựng ứng dụng web",
            strength: "weak",
          },
        ],
        red_flags: [],
        warnings: [],
        redacted_fields: ["full_name", "email"],
        gaps_to_probe: [
          "frontend.component_design",
          "frontend.state_management",
        ],
        missing_competencies: ["frontend.state_management"],
        weak_competencies: ["frontend.component_design"],
        injection_detected: true,
      },
    });
  });

  await page.goto("/profiles");
  await expect(page.locator("#jd")).toHaveCount(0);
  await page.getByLabel("Vị trí mục tiêu").selectOption("frontend");
  await page.getByLabel("Cấp độ mục tiêu").selectOption("junior");
  await page.getByRole("button", { name: "Lưu mục tiêu" }).click();

  // No upfront role/level selectors on Step 1 upload screen
  await expect(page.locator("select[name=role]")).toHaveCount(0);
  await expect(page.locator("select[name=target_level]")).toHaveCount(0);

  // Case 1: Unsupported role -> blocked, but redacted CV preview is still accessible
  await page.locator("#jd").fill("Tuyển Mobile Flutter 1-2 năm kinh nghiệm");
  await page.locator("#cv").setInputFiles({
    name: "test.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("sample"),
  });
  await page.getByRole("button", { name: "Tiếp tục xác nhận" }).click();
  await expect(page.getByText("Không thể tiếp tục với JD này")).toBeVisible();
  await expect(
    page.getByText("Vị trí nhận diện: Mobile Developer"),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Bắt đầu" })).toHaveCount(0);

  await page.getByRole("button", { name: "Xem CV sau khi che PII" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  await expect(
    dialog.getByText("Built Flutter apps. Contact: [EMAIL]"),
  ).toBeVisible();
  await expect(dialog.getByText("Đã che: Email")).toBeVisible();
  await dialog.getByRole("button", { name: "Đóng", exact: true }).last().click();
  await expect(dialog).toBeHidden();

  // Return to input preserving uploaded CV
  await page.getByRole("button", { name: "Đổi CV / JD" }).click();
  await expect(page.getByText("test.pdf")).toBeVisible();

  // Case 2: Level mismatch (Senior) -> warns, leaves level blank, back discards staging
  await page
    .locator("#jd")
    .fill("Senior Backend Developer thiết kế hệ thống REST API");
  await page.getByRole("button", { name: "Tiếp tục xác nhận" }).click();
  await expect(page.getByText(/Thông báo lệch level/)).toBeVisible();
  const startBtn = page.getByRole("button", { name: "Bắt đầu" });
  await expect(startBtn).toBeDisabled();
  await page.getByLabel("Level", { exact: true }).selectOption("junior");
  await expect(startBtn).toBeEnabled();

  await page.getByRole("button", { name: "Quay lại" }).click();
  await expect.poll(() => discardedIds).toContain("prep-senior");

  // Case 3: Inferred Backend Junior -> edit redacted CV to hide extra info, edit target, start via prepare_id
  await page
    .locator("#jd")
    .fill("Build REST API, yêu cầu 1-2 năm kinh nghiệm");
  await page.getByRole("button", { name: "Tiếp tục xác nhận" }).click();
  await expect(
    page.getByText("Backend Developer", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Junior", { exact: true })).toBeVisible();
  await expect(page.getByText("JD yêu cầu 1–2 năm kinh nghiệm.")).toBeVisible();

  await page.getByRole("button", { name: "Xem / Sửa CV sau che PII" }).click();
  const editDialog = page.getByRole("dialog");
  const cvEditor = editDialog.getByLabel("Nội dung CV sau khi che PII");
  await expect(cvEditor).toHaveValue(/\[FULL_NAME\] \[EMAIL\]/);
  await cvEditor.fill("Xây dựng ứng dụng web tại [REDACTED]. Liên hệ: [FULL_NAME] [EMAIL]");
  await editDialog.getByRole("button", { name: "Lưu thay đổi" }).click();
  await expect(editDialog).toBeHidden();
  await expect(page.getByText("Đã chỉnh sửa thủ công")).toBeVisible();
  expect(patchedCvs).toEqual([
    {
      id: "prep-ok",
      redacted_cv:
        "Xây dựng ứng dụng web tại [REDACTED]. Liên hệ: [FULL_NAME] [EMAIL]",
    },
  ]);

  await page.getByRole("button", { name: "Sửa vị trí" }).click();
  await page.getByLabel("Vị trí", { exact: true }).selectOption("frontend");
  await page.getByRole("button", { name: "Sửa level" }).click();
  await page.getByLabel("Level", { exact: true }).selectOption("intern");
  await page.getByRole("button", { name: "Bắt đầu" }).click();

  // Step 3 result shows priority labels (Bắt buộc / Ưu tiên) and status badges cleanly
  await expect(
    page.locator(".profile-badge.missing").getByText("Thiếu bằng chứng", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.locator(".profile-badge.weak").getByText("Bằng chứng yếu", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.locator(".profile-imp-pill.must_have").getByText("Bắt buộc", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(
    page.locator(".profile-imp-pill.nice_to_have").getByText("Ưu tiên", {
      exact: true,
    }),
  ).toBeVisible();
  await expect(page.getByText(/nội dung ẩn/)).toBeVisible();

  // Filter toolbar narrows the flat list to must-have requirements
  await page.getByRole("button", { name: "Bắt buộc (1)" }).click();
  await expect(page.locator(".profile-res-row")).toHaveCount(1);
  await page.getByRole("button", { name: "Tất cả (2)" }).click();
  await expect(page.locator(".profile-res-row")).toHaveCount(2);
  expect(submittedProfiles).toHaveLength(1);
  expect(submittedProfiles[0]).toEqual({
    prepare_id: "prep-ok",
    role: "frontend",
    target_level: "intern",
  });
  expect(saves).toBe(1);
});

test("candidates can pick saved CV and JD from vault, confirm prepared target, and configure AI mock interview", async ({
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
            jd_text:
              "Build scalable REST API with FastAPI (1-2 năm kinh nghiệm)",
            created_at: 1766700000,
            updated_at: 1766700000,
          },
        ],
        retention_days: 90,
      },
    }),
  );
  await page.route("**/api/practice/memory", (route) =>
    route.fulfill({
      json: {
        memory: { target_role: "frontend", target_level: "intern" },
        retention_days: 90,
      },
    }),
  );

  let preparePayload: Record<string, unknown> | null = null;
  await page.route("**/api/profiles/prepare", (route) => {
    preparePayload = route.request().postDataJSON();
    return route.fulfill({
      json: {
        prepare_id: "prep-vault-1",
        target: {
          role: "backend",
          detected_role_label: "Backend Developer",
          role_supported: true,
          role_reason: "JD yêu cầu phát triển REST API với FastAPI.",
          role_quote: "FastAPI",
          level: "junior",
          detected_level_label: "Junior",
          level_source: "experience",
          level_mismatch: false,
          level_reason: "JD yêu cầu 1–2 năm kinh nghiệm.",
          level_quote: "1-2 năm kinh nghiệm",
          injection_detected: false,
          available_roles: ["backend"],
        },
        redacted_cv_text: "Built FastAPI services",
        redacted_fields: [],
        cv_injection_detected: false,
        cv_char_count: 22,
        cv_error: null,
      },
    });
  });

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
            importance: "must_have",
            source_quote_jd: "REST API",
          },
        ],
        evidence_in_cv: [],
        red_flags: [],
        warnings: [],
        redacted_fields: [],
        gaps_to_probe: ["backend.api_design"],
        missing_competencies: ["backend.api_design"],
        weak_competencies: [],
        injection_detected: false,
      },
    });
  });

  await page.goto("/practice?mode=profile&job_id=job-saved-1&cv_id=cv-saved-1");
  await expect(page.locator("#jd")).toHaveValue(
    "Build scalable REST API with FastAPI (1-2 năm kinh nghiệm)",
  );
  await expect(
    page.locator(".vault-selected-chip").getByText("CV Backend PDF"),
  ).toBeVisible();

  await page.getByRole("button", { name: "Tiếp tục xác nhận" }).click();
  expect(preparePayload).toMatchObject({
    jd: "Build scalable REST API with FastAPI (1-2 năm kinh nghiệm)",
    cv_id: "cv-saved-1",
  });
  await expect(
    page.getByText("Backend Developer", { exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Junior", { exact: true })).toBeVisible();
  await expect(page.getByText("JD yêu cầu 1–2 năm kinh nghiệm.")).toBeVisible();

  await page.getByRole("button", { name: "Bắt đầu" }).click();
  expect(submittedPayload).toEqual({
    prepare_id: "prep-vault-1",
    role: "backend",
    target_level: "junior",
  });
  await expect(
    page.getByRole("button", { name: "Bắt đầu phỏng vấn" }),
  ).toBeVisible();
});

test("insufficient JD level basis leaves level empty until candidate selects one", async ({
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
    route.fulfill({ json: { "backend.api_design": "Thiết kế API" } }),
  );
  await page.route("**/api/profiles/library", (route) =>
    route.fulfill({ status: 404 }),
  );
  await page.route("**/api/practice/memory", (route) =>
    route.fulfill({
      json: { memory: { target_role: "backend", target_level: "intern" } },
    }),
  );
  await page.route("**/api/profiles/prepare", (route) =>
    route.fulfill({
      json: {
        prepare_id: "prep-empty-level",
        target: {
          role: "backend",
          detected_role_label: "Backend Developer",
          role_supported: true,
          role_reason: "JD đề cập Python và SQL.",
          role_quote: "Python",
          level: null,
          detected_level_label: null,
          level_source: "insufficient",
          level_mismatch: false,
          level_reason:
            "Không đủ căn cứ trong JD để xác định cấp độ. Vui lòng tự chọn cấp độ phù hợp.",
          level_quote: null,
          injection_detected: false,
          available_roles: ["backend", "frontend"],
        },
        redacted_cv_text: "Python & SQL developer",
        redacted_fields: [],
        cv_injection_detected: false,
        cv_char_count: 22,
        cv_error: null,
      },
    }),
  );

  await page.goto("/profiles");
  await page.locator("#jd").fill("Backend Developer biết Python và SQL.");
  await page.locator("#cv").setInputFiles({
    name: "cv.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("sample"),
  });
  await page.getByRole("button", { name: "Tiếp tục xác nhận" }).click();

  await expect(
    page.getByText(/Không đủ căn cứ trong JD để xác định cấp độ/),
  ).toBeVisible();
  const startBtn = page.getByRole("button", { name: "Bắt đầu" });
  await expect(startBtn).toBeDisabled();
  await page.getByLabel("Level", { exact: true }).selectOption("intern");
  await expect(startBtn).toBeEnabled();
});

test("centered stepper and back navigation support 3 <-> 2 <-> 1 without redundant AI calls and re-analyze cleanly after edits", async ({
  page,
}) => {
  let prepareCalls = 0;
  const analyzedBodies: Array<Record<string, unknown>> = [];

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
    route.fulfill({ json: { "backend.api_design": "Thiết kế API" } }),
  );
  await page.route("**/api/profiles/library", (route) =>
    route.fulfill({ status: 404 }),
  );
  await page.route("**/api/practice/memory", (route) =>
    route.fulfill({
      json: {
        memory: { target_role: "backend", target_level: "junior" },
        retention_days: 90,
      },
    }),
  );
  await page.route("**/api/profiles/prepare", (route) => {
    prepareCalls += 1;
    return route.fulfill({
      json: {
        prepare_id: `prep-nav-${prepareCalls}`,
        target: {
          role: "backend",
          detected_role_label: "Backend Developer",
          role_supported: true,
          role_reason: "JD yêu cầu thiết kế REST API.",
          role_quote: "REST API",
          level: "junior",
          detected_level_label: "Junior",
          level_source: "experience",
          level_mismatch: false,
          level_reason: "JD yêu cầu 1–2 năm kinh nghiệm.",
          level_quote: "1-2 năm kinh nghiệm",
          injection_detected: false,
          available_roles: ["backend", "frontend"],
        },
        redacted_cv_text: "Built FastAPI services",
        redacted_fields: [],
        cv_injection_detected: false,
        cv_char_count: 22,
        cv_error: null,
      },
    });
  });
  await page.route("**/api/profiles", (route) => {
    const body = route.request().postDataJSON();
    analyzedBodies.push(body);
    return route.fulfill({
      json: {
        role: body.role,
        target_level: body.target_level,
        required_competencies: [
          {
            competency_id: "backend.api_design",
            weight: 1,
            importance: "must_have",
            source_quote_jd: "REST API",
          },
        ],
        evidence_in_cv: [],
        gaps_to_probe: ["backend.api_design"],
        missing_competencies: ["backend.api_design"],
        weak_competencies: [],
        red_flags: [],
        warnings: [],
        redacted_fields: [],
        injection_detected: false,
      },
    });
  });
  await page.route("**/api/practice/preview", (route) =>
    route.fulfill({
      json: {
        role: "backend",
        level: "junior",
        total_duration_min: 30,
        oral_duration_min: 30,
        total_questions: 4,
        can_start: true,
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

  await page.goto("/practice");

  // Header action hierarchy & semantic CV card badge
  const main = page.getByRole("main");
  await expect(main.getByRole("link", { name: "Luyện nhanh" })).toHaveClass(
    /practice-btn-tonal/,
  );
  await expect(
    main.getByRole("link", { name: "Lịch sử luyện tập" }),
  ).toHaveClass(/practice-btn-ghost/);
  await expect(page.locator(".profile-input-card .vault-icon-badge.cv")).toHaveCount(1);
  await expect(page.locator(".profile-input-card .vault-icon-badge.pdf")).toHaveCount(0);

  // Step 1 -> Step 2 -> Step 3
  await page.locator("#jd").fill("Backend Developer REST API 1-2 năm kinh nghiệm");
  await page.locator("#cv").setInputFiles({
    name: "candidate-cv.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("sample"),
  });
  await page.getByRole("button", { name: "Tiếp tục xác nhận" }).click();
  await page.getByRole("button", { name: "Bắt đầu" }).click();
  await expect(
    page.getByRole("heading", { name: "Backend Developer · Junior" }),
  ).toBeVisible();
  await expect(page.locator(".profile-res-row")).toHaveCount(0);
  await expect(page.locator(".setup-comp-box")).toHaveCount(0);
  await page
    .getByRole("button", { name: /Xem đối chiếu chi tiết 1 năng lực/ })
    .click();
  await expect(page.locator(".profile-res-row")).toHaveCount(1);
  await expect(
    page.locator(".profile-res-row .profile-imp-pill.must_have").first(),
  ).toHaveText("Bắt buộc");
  expect(prepareCalls).toBe(1);
  expect(analyzedBodies).toHaveLength(1);

  // Step 3 -> Step 2 -> back to Step 3 unchanged (zero extra AI calls)
  await page.getByRole("button", { name: "Quay lại xác nhận & PII" }).click();
  await expect(
    page.getByRole("heading", { name: "Xác nhận vị trí & cấp độ" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Tiếp tục Thiết lập & Phỏng vấn" }).click();
  await expect(
    page.getByRole("heading", { name: "Backend Developer · Junior" }),
  ).toBeVisible();
  expect(prepareCalls).toBe(1);
  expect(analyzedBodies).toHaveLength(1);

  // Step 3 -> Step 1 via centered stepper preserves JD & CV
  const stepper = page.getByRole("navigation", {
    name: "Tiến trình phân tích hồ sơ",
  });
  await stepper.getByRole("button", { name: "Tải JD & CV" }).click();
  await expect(page.locator("#jd")).toHaveValue(
    "Backend Developer REST API 1-2 năm kinh nghiệm",
  );
  await expect(page.getByText("candidate-cv.pdf")).toBeVisible();

  // Jump back to Step 2 via stepper, change level to Intern, and re-analyze
  await stepper.getByRole("button", { name: "Xác nhận mục tiêu & PII" }).click();
  await page.getByRole("button", { name: "Sửa level" }).click();
  await page.getByLabel("Level", { exact: true }).selectOption("intern");
  await page.getByRole("button", { name: "Phân tích lại" }).click();
  await expect(
    page.getByRole("heading", { name: "Backend Developer · Intern" }),
  ).toBeVisible();
  expect(prepareCalls).toBe(2);
  expect(analyzedBodies).toHaveLength(2);
  expect(analyzedBodies[1]).toEqual({
    prepare_id: "prep-nav-2",
    role: "backend",
    target_level: "intern",
  });
});
