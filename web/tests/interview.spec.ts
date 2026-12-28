import { test, expect } from "@playwright/test";

test("hybrid interview keeps question pinned, collapses history, supports voice, skip and early end", async ({
  page,
}) => {
  await page.addInitScript(() => {
    class MockSpeechRecognition {
      lang = "vi-VN";
      continuous = false;
      interimResults = false;
      onresult: ((event: unknown) => void) | null = null;
      onerror: ((event: unknown) => void) | null = null;
      onend: (() => void) | null = null;
      start() {
        setTimeout(() => {
          this.onresult?.({
            resultIndex: 0,
            results: [
              {
                isFinal: true,
                length: 1,
                0: {
                  transcript: "Tôi dùng idempotency key để chống trùng lặp.",
                },
              },
            ],
          });
        }, 40);
      }
      stop() {
        this.onend?.();
      }
    }
    (window as unknown as Record<string, unknown>).SpeechRecognition =
      MockSpeechRecognition;
  });

  const q1 = {
    id: "backend.api.01",
    competency: "backend.api_design",
    text: "Làm thế nào để thiết kế REST API đảm bảo idempotency cho thao tác thanh toán?",
  };
  const q2 = {
    id: "backend.db.01",
    competency: "backend.database",
    text: "Khi nào bạn nên đánh composite index thay vì index đơn lẻ trong PostgreSQL?",
  };
  const q3 = {
    id: "backend.cache.01",
    competency: "backend.caching",
    text: "Bạn xử lý cache stampede khi khóa nóng hết hạn đồng loạt như thế nào?",
  };

  let state: Record<string, unknown> = {
    session_id: "11111111-1111-1111-1111-111111111111",
    version: 0,
    consent_at: 1735000000,
    status: "active",
    turn: 1,
    coding_active: false,
    question_id: q1.id,
    question_text: q1.text,
    competency_id: q1.competency,
    question_number: 1,
    total_questions: 3,
    follow_ups: 0,
    remaining_seconds: 1500,
    section_remaining_seconds: 252,
    resume_until: null,
    decision: {
      action: "start",
      reason: "consent",
      utterance: q1.text,
      referenced_answer_span: null,
    },
    transcript: [],
  };

  await page.route("**/api/practice/memory", (route) =>
    route.fulfill({
      json: { memory: { target_role: "backend", target_level: "intern" } },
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
    route.fulfill({
      json: {
        "backend.api_design": "Thiết kế API",
        "backend.database": "Cơ sở dữ liệu",
        "backend.caching": "Bộ nhớ đệm",
      },
    }),
  );
  await page.route("**/api/practice/*/feedback", (route) =>
    route.fulfill({ status: 404, json: { detail: "Phiên chưa có kết quả." } }),
  );
  await page.route("**/api/interviews/**", async (route) => {
    const url = route.request().url();
    const method = route.request().method();

    if (url.endsWith("/coding")) {
      return route.fulfill({
        json: {
          available: [],
          task: null,
          public: null,
          hidden_passed: null,
          question_index: null,
          question: null,
          completed: false,
        },
      });
    }
    if (method === "GET") {
      return route.fulfill({ json: state });
    }
    const body = route.request().postDataJSON();
    if (url.endsWith("/answers")) {
      const transcript = [...(state.transcript as Record<string, unknown>[])];
      if (body.turn === 1) {
        const followUp = {
          action: "follow_up",
          reason: "grounded_probe",
          utterance:
            "Nếu hai request có cùng idempotency key đến đồng thời thì bạn khóa ở tầng nào?",
          referenced_answer_span: "idempotency key",
        };
        transcript.push({
          turn: 1,
          at: 1735000030,
          competency_id: q1.competency,
          question_id: q1.id,
          prompt: q1.text,
          answer: body.answer,
          guard: "clean",
          decision: followUp,
        });
        state = {
          ...state,
          version: (state.version as number) + 1,
          turn: 2,
          follow_ups: 1,
          decision: followUp,
          transcript,
        };
        return route.fulfill({ json: state });
      }
      if (body.turn === 2) {
        const nextDecision = {
          action: "next_section",
          reason: "clean",
          utterance: q2.text,
          referenced_answer_span: null,
        };
        transcript.push({
          turn: 2,
          at: 1735000090,
          competency_id: q1.competency,
          question_id: q1.id,
          prompt: (state.decision as { utterance: string }).utterance,
          answer: body.answer,
          guard: "clean",
          decision: nextDecision,
        });
        state = {
          ...state,
          version: (state.version as number) + 1,
          turn: 3,
          question_id: q2.id,
          question_text: q2.text,
          competency_id: q2.competency,
          question_number: 2,
          follow_ups: 0,
          decision: nextDecision,
          transcript,
        };
        return route.fulfill({ json: state });
      }
      if (body.turn === 3) {
        const nextDecision = {
          action: "next_section",
          reason: "unknown",
          utterance: q3.text,
          referenced_answer_span: null,
        };
        transcript.push({
          turn: 3,
          at: 1735000120,
          competency_id: q2.competency,
          question_id: q2.id,
          prompt: q2.text,
          answer: body.answer,
          guard: "unknown",
          decision: nextDecision,
        });
        state = {
          ...state,
          version: (state.version as number) + 1,
          turn: 4,
          question_id: q3.id,
          question_text: q3.text,
          competency_id: q3.competency,
          question_number: 3,
          follow_ups: 0,
          decision: nextDecision,
          transcript,
        };
        return route.fulfill({ json: state });
      }
    }
    if (url.endsWith("/pause")) {
      state = {
        ...state,
        version: (state.version as number) + 1,
        status: "paused",
        turn: null,
        resume_until: 1735086400,
      };
      return route.fulfill({ json: state });
    }
    if (url.endsWith("/resume")) {
      state = {
        ...state,
        version: (state.version as number) + 1,
        status: "active",
        turn: 4,
        resume_until: null,
      };
      return route.fulfill({ json: state });
    }
    if (url.endsWith("/end")) {
      state = {
        ...state,
        version: (state.version as number) + 1,
        status: "ended",
        turn: null,
        question_id: null,
        question_text: null,
        competency_id: null,
        question_number: null,
        remaining_seconds: 0,
        section_remaining_seconds: 0,
        follow_ups: 0,
        decision: {
          action: "end",
          reason: "candidate_ended",
          utterance: "Cảm ơn bạn đã tham gia. Buổi phỏng vấn đã kết thúc.",
          referenced_answer_span: null,
        },
      };
      return route.fulfill({ json: state });
    }
    return route.continue();
  });

  await page.goto("/practice?session=11111111-1111-1111-1111-111111111111");

  // Hard shell shows progress, topic, timer, and pinned original question
  await expect(page.getByText("Câu 1 / 3")).toBeVisible();
  await expect(page.getByText("Thiết kế API")).toBeVisible();
  await expect(page.locator(".interview-pinned-text")).toHaveText(q1.text);

  // Voice button works and appends recognized Vietnamese speech
  const voiceButton = page.getByRole("button", {
    name: "Bật nhập bằng giọng nói",
  });
  await expect(voiceButton).toBeVisible();
  await voiceButton.click();
  await expect(page.getByLabel("Câu trả lời")).toHaveValue(/idempotency key/);

  // Submit turn 1 -> AI probes while original question stays pinned
  await page.getByRole("button", { name: "Gửi câu trả lời" }).click();
  await expect(page.locator(".interview-pinned-text")).toHaveText(q1.text);
  await expect(page.getByText("Câu hỏi xoáy")).toBeVisible();
  await expect(page.locator(".interview-quote")).toContainText(
    "idempotency key",
  );
  await expect(page.getByText("Hỏi xoáy 1/2")).toBeVisible();

  // Submit turn 2 -> automatically moves to Q2, resets thread, collapses Q1 into history
  await page
    .getByLabel("Câu trả lời")
    .fill("Tôi dùng unique constraint trên bảng idempotency ở PostgreSQL.");
  await page.getByRole("button", { name: "Gửi câu trả lời" }).click();
  await expect(page.getByText("Câu 2 / 3")).toBeVisible();
  await expect(page.locator(".interview-pinned-text")).toHaveText(q2.text);
  await expect(
    page.getByText("Đã thu gọn Câu 1 vào lịch sử · Chuyển sang Câu 2"),
  ).toBeVisible();

  // Expand collapsed Question 1 via transition link
  await page.getByRole("button", { name: "Xem lại Câu 1" }).click();
  await expect(page.locator(`[id="history-q-${q1.id}"]`)).toContainText(
    "unique constraint",
  );

  // Skip Question 2 via confirmation modal
  await page.getByRole("button", { name: "Bỏ qua câu này" }).click();
  const skipRequest = page.waitForRequest("**/api/interviews/*/answers");
  await page.getByRole("button", { name: "Xác nhận bỏ qua" }).click();
  expect((await skipRequest).postDataJSON()).toEqual({
    turn: 3,
    answer: "Bỏ qua",
  });
  await expect(page.getByText("Câu 3 / 3")).toBeVisible();
  await expect(page.locator(".interview-pinned-text")).toHaveText(q3.text);
  await expect(page.locator(`[id="history-q-${q2.id}"]`)).toContainText(
    "Đã bỏ qua",
  );

  // Pause and resume
  await page.getByRole("button", { name: "Tạm dừng" }).click();
  await expect(page.getByText("Buổi phỏng vấn đang tạm dừng")).toBeVisible();
  await page.getByRole("button", { name: "Tiếp tục phỏng vấn" }).click();
  await expect(page.locator(".interview-pinned-text")).toHaveText(q3.text);

  // Responsive check at 390px mobile width
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();

  // End early via confirmation modal -> transitions to grading options
  await page.getByRole("button", { name: "Kết thúc sớm" }).click();
  const endRequest = page.waitForRequest("**/api/interviews/*/end");
  await page.getByRole("button", { name: "Kết thúc và chấm điểm" }).click();
  expect((await endRequest).postDataJSON()).toHaveProperty("version");
  await expect(page.getByText("Buổi phỏng vấn đã kết thúc")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Chấm theo rubric" }),
  ).toBeVisible();
});

test("candidate previews competency allocation, configures coding budget, switches competencies freely, and admin edits coding task time", async ({
  page,
}) => {
  let lastPreviewBody: Record<string, unknown> | null = null;
  let lastStartBody: Record<string, unknown> | null = null;

  await page.route("**/api/session", (route) =>
    route.fulfill({
      json: {
        id: "cand-2",
        name: "Trần An",
        email: "an@example.org",
        role: "candidate",
      },
    }),
  );
  await page.route("**/api/competencies", (route) =>
    route.fulfill({
      json: {
        "backend.api_design": "Thiết kế API",
        "backend.database": "Cơ sở dữ liệu",
        "backend.security_basics": "Bảo mật ứng dụng",
      },
    }),
  );
  await page.route("**/api/practice/memory", (route) =>
    route.fulfill({
      json: {
        memory: { target_role: "backend", target_level: "junior" },
        retention_days: 90,
      },
    }),
  );
  await page.route("**/api/profiles/library", (route) =>
    route.fulfill({ status: 404 }),
  );
  await page.route("**/api/profiles/prepare", (route) =>
    route.fulfill({
      json: {
        prepare_id: "prep-practice-1",
        target: {
          role: "backend",
          detected_role_label: "Backend Developer",
          role_supported: true,
          role_reason: "JD yêu cầu REST API, SQL và bảo mật.",
          role_quote: "REST API, SQL, Security",
          level: "junior",
          detected_level_label: "Junior",
          level_source: "experience",
          level_mismatch: false,
          level_reason: "JD yêu cầu 1–2 năm kinh nghiệm.",
          level_quote: "1-2 năm kinh nghiệm",
          injection_detected: false,
          available_roles: ["backend", "frontend"],
        },
        redacted_cv_text: "Built FastAPI services with PostgreSQL",
        redacted_fields: [],
        cv_injection_detected: false,
        cv_char_count: 38,
        cv_error: null,
      },
    }),
  );
  await page.route("**/api/profiles", (route) =>
    route.fulfill({
      json: {
        role: "backend",
        target_level: "junior",
        required_competencies: [
          {
            competency_id: "backend.api_design",
            weight: 1,
            source_quote_jd: "REST API",
          },
          {
            competency_id: "backend.database",
            weight: 1,
            source_quote_jd: "SQL",
          },
          {
            competency_id: "backend.security_basics",
            weight: 1,
            source_quote_jd: "Security",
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
    }),
  );
  await page.route("**/api/practice/preview", (route) => {
    const body = route.request().postDataJSON();
    lastPreviewBody = body;
    const codingEnabled = Boolean(body.coding?.enabled);
    const codingMin = codingEnabled ? (body.coding?.minutes ?? 5) : 0;
    const selectedIds: string[] =
      body.request.selected_competencies ??
      body.request.required_competencies?.map(
        (item: { competency_id: string }) => item.competency_id,
      ) ?? ["backend.api_design", "backend.database", "backend.security_basics"];
    const oral = Math.max(0, body.request.duration_min - codingMin);
    const perSection = selectedIds.length
      ? Math.max(1, Math.floor(oral / selectedIds.length))
      : 0;
    return route.fulfill({
      json: {
        role: body.request.profile?.role ?? body.request.role,
        level: body.request.profile?.target_level ?? body.request.target_level,
        total_duration_min: body.request.duration_min,
        oral_duration_min: oral,
        total_questions: selectedIds.length * 2,
        can_start: selectedIds.length > 0 && oral > 0,
        sections: selectedIds.map((competency_id) => ({
          competency_id,
          name:
            competency_id === "backend.api_design"
              ? "Thiết kế API"
              : competency_id === "backend.database"
                ? "Cơ sở dữ liệu"
                : "Bảo mật ứng dụng",
          question_count: 2,
          time_budget_min: perSection,
          gap_to_probe: false,
        })),
        uncovered_competencies: [],
        warnings: [],
        coding: {
          enabled: codingEnabled,
          difficulty: body.coding?.difficulty ?? "easy",
          allocated_minutes: codingMin,
          eligible_count: 5,
          options: [
            { difficulty: "easy", task_count: 5, default_minutes: 5 },
            { difficulty: "medium", task_count: 0, default_minutes: 10 },
            { difficulty: "hard", task_count: 0, default_minutes: 15 },
          ],
        },
      },
    });
  });

  const sessionId = "22222222-2222-2222-2222-222222222222";
  let activeSession: Record<string, unknown> = {
    session_id: sessionId,
    version: 0,
    consent_at: 1735000000,
    status: "active",
    turn: 1,
    coding_active: false,
    coding_enabled: true,
    coding_completed: false,
    coding_pending: false,
    coding_budget_min: 5,
    coding_difficulty: "easy",
    section_index: 0,
    question_id: "q-api-1",
    question_text: "Câu hỏi gốc về Thiết kế API?",
    competency_id: "backend.api_design",
    question_number: 1,
    total_questions: 4,
    follow_ups: 0,
    remaining_seconds: 1800,
    section_remaining_seconds: 750,
    resume_until: null,
    sections: [
      {
        index: 0,
        competency_id: "backend.api_design",
        question_count: 2,
        answered_questions: 0,
        time_budget_min: 12,
        remaining_seconds: 720,
        status: "active",
      },
      {
        index: 1,
        competency_id: "backend.database",
        question_count: 2,
        answered_questions: 0,
        time_budget_min: 13,
        remaining_seconds: 780,
        status: "pending",
      },
    ],
    decision: {
      action: "start",
      reason: "consent",
      utterance: "Câu hỏi gốc về Thiết kế API?",
      referenced_answer_span: null,
    },
    transcript: [],
  };

  await page.route("**/api/practice/start", (route) => {
    lastStartBody = route.request().postDataJSON();
    return route.fulfill({ status: 201, json: activeSession });
  });
  await page.route("**/api/interviews/**", (route) => {
    const url = route.request().url();
    if (url.endsWith("/coding")) {
      return route.fulfill({
        json: {
          version: 1,
          available: [
            {
              task_id: "ct-01",
              title: "Thêm phần tử vào danh sách",
              language: "python",
              difficulty: "easy",
              est_minutes: 5,
            },
          ],
          task: null,
          public: null,
          hidden_passed: null,
          question_index: null,
          question: null,
          completed: false,
        },
      });
    }
    if (url.endsWith("/section")) {
      const body = route.request().postDataJSON();
      activeSession = {
        ...activeSession,
        version: 1,
        section_index: body.section_index,
        question_id: "q-db-1",
        question_text: "Câu hỏi gốc về Cơ sở dữ liệu?",
        competency_id: "backend.database",
        question_number: 3,
        sections: [
          {
            index: 0,
            competency_id: "backend.api_design",
            question_count: 2,
            answered_questions: 0,
            time_budget_min: 12,
            remaining_seconds: 700,
            status: "pending",
          },
          {
            index: 1,
            competency_id: "backend.database",
            question_count: 2,
            answered_questions: 0,
            time_budget_min: 13,
            remaining_seconds: 780,
            status: "active",
          },
        ],
        decision: {
          action: "next_section",
          reason: "section_switch",
          utterance: "Câu hỏi gốc về Cơ sở dữ liệu?",
          referenced_answer_span: null,
        },
      };
      return route.fulfill({ json: activeSession });
    }
    return route.fulfill({ json: activeSession });
  });

  await page.goto("/practice");

  // Manual "Theo vị trí" switcher is hidden; JD & CV flow is the default on /practice
  await expect(page.getByRole("button", { name: "Theo vị trí" })).toHaveCount(
    0,
  );
  await page
    .locator("#jd")
    .fill("Backend Developer REST API, SQL, Security (1-2 năm kinh nghiệm)");
  await page.locator("#cv").setInputFiles({
    name: "cv.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("sample"),
  });
  await page.getByRole("button", { name: "Tiếp tục xác nhận" }).click();
  await page.getByRole("button", { name: "Bắt đầu" }).click();

  // Preview displays competencies, question counts, and allocated times
  const preview = page.getByLabel("Xem trước kế hoạch phỏng vấn");
  await expect(preview).toContainText("Thiết kế API");
  await expect(preview).toContainText("2 câu");

  // Deselect Security to practice only API + Database
  await page.getByRole("button", { name: /Bảo mật ứng dụng/ }).click();
  await expect(preview).not.toContainText("Bảo mật ứng dụng");

  // Toggle coding on -> shows 5 min coding allocated inside 30 min total (25 min oral)
  await page
    .getByRole("switch", { name: "Bật hoặc tắt bài lập trình" })
    .click();
  await expect(preview).toContainText("Bài lập trình · Mức Dễ");
  await expect(preview).toContainText("Hỏi đáp: 25 phút");
  await expect(preview).toContainText("Bài lập trình: 5 phút");
  expect(lastPreviewBody).toMatchObject({
    coding: { enabled: true, difficulty: "easy" },
  });

  // Start practice (consent checkbox stays the single checkbox on the page!)
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Bắt đầu phỏng vấn" }).click();
  await expect(page).toHaveURL(new RegExp(sessionId));
  expect(lastStartBody).toMatchObject({
    coding: { enabled: true, difficulty: "easy" },
  });

  // Switch freely to Database via Competency Navigator
  const nav = page.getByRole("navigation", {
    name: "Chọn năng lực để luyện tự do",
  });
  await expect(nav).toContainText("Bài lập trình · Dễ");
  await nav.getByRole("button", { name: /Cơ sở dữ liệu/ }).click();
  await expect(page.locator(".interview-pinned-text")).toHaveText(
    "Câu hỏi gốc về Cơ sở dữ liệu?",
  );
  await expect(page.getByText("Câu 3 / 4")).toBeVisible();
});

test("admin configures coding task difficulty and time budget", async ({
  page,
}) => {
  const rows = [
    {
      task_id: "ct-01",
      title: "Thêm phần tử vào danh sách",
      language: "python",
      entrypoint: "add_item",
      difficulty: "easy",
      est_minutes: 5,
      statement: "Viết hàm add_item.",
      starter_code: "def add_item(v, items=None):\n    return []\n",
      driver_code: "",
      public_tests: [{ id: "s1", input: ["a"], expected: ["a"] }],
      hidden_tests: [],
      reference_solution: "",
      discussion_prompts: ["Giải thích độ phức tạp"],
      published: true,
      verified_at: null,
      is_custom: false,
    },
  ];
  await page.route("**/api/session", (route) =>
    route.fulfill({
      json: {
        id: "admin-1",
        name: "Admin",
        email: "admin@example.org",
        role: "admin",
      },
    }),
  );
  await page.route("**/api/questions", (route) =>
    route.fulfill({ json: { questions: [], competencies: {} } }),
  );
  await page.route("**/api/admin/coding-tasks", (route) =>
    route.fulfill({ json: rows }),
  );
  await page.route("**/api/admin/coding-tasks/ct-01", (route) => {
    const body = route.request().postDataJSON();
    rows[0] = { ...rows[0], ...body };
    return route.fulfill({ json: rows[0] });
  });

  await page.goto("/coding");
  await expect(
    page.getByRole("heading", { name: "Kho bài Coding & Sandbox" }),
  ).toBeVisible();
  await page.getByLabel("Độ khó ct-01").selectOption("medium");
  await expect(page.getByLabel("Thời gian ct-01")).toHaveValue("10");
  await page.getByLabel("Thời gian ct-01").fill("12");
  const saved = page.waitForRequest("**/api/admin/coding-tasks/ct-01");
  await page.getByRole("button", { name: "Lưu thay đổi" }).click();
  expect((await saved).postDataJSON()).toMatchObject({
    difficulty: "medium",
    est_minutes: 12,
  });
  await expect(page.getByText("Đã lưu cấu hình bài lập trình.")).toBeVisible();
});
