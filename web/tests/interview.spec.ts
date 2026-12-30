import { test, expect } from "@playwright/test";

test("live chatbot conducts greeting, grounded follow-up, voice, skip, coding modal + chat explain, recovery offer, pause and early end without manual navigation", async ({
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

  const q1Text =
    "Làm thế nào để thiết kế REST API đảm bảo idempotency cho thao tác thanh toán?";
  const q2Text =
    "Khi nào bạn nên đánh composite index thay vì index đơn lẻ trong PostgreSQL?";

  const chat: Record<string, unknown>[] = [
    {
      id: "msg-1",
      role: "assistant",
      kind: "greeting",
      text: "Xin chào! Mình là AI Interviewer. Khi nào bạn sẵn sàng, hãy nhắn lại để mình bắt đầu nhé.",
      at: 1735000000,
    },
  ];

  let state: Record<string, unknown> = {
    session_id: "11111111-1111-1111-1111-111111111111",
    version: 0,
    consent_at: 1735000000,
    phase: "intro",
    status: "active",
    turn: 1,
    can_skip: false,
    coding_active: false,
    coding_enabled: true,
    coding_completed: false,
    coding_pending: false,
    coding_budget_min: 5,
    coding_explain_index: null,
    coding_explain_prompt: null,
    question_id: null,
    question_text: null,
    competency_id: null,
    question_number: null,
    total_questions: 0,
    follow_ups: 0,
    remaining_seconds: 1500,
    section_remaining_seconds: 1500,
    resume_until: null,
    sections: [],
    chat: [...chat],
    decision: {
      action: "start",
      reason: "greeting",
      utterance: chat[0].text,
      referenced_answer_span: null,
    },
    transcript: [],
  };

  let codingAssigned = false;
  let codingSubmitted = false;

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
      if (method === "POST") {
        codingAssigned = true;
        const invite = chat.find((m) => m.kind === "coding_invite");
        if (invite) {
          invite.coding_status = "active";
          invite.coding_task_title = "Tính tổng hai số";
          invite.coding_language = "python";
        }
        state = {
          ...state,
          version: (state.version as number) + 1,
          coding_active: true,
          coding_pending: false,
          chat: [...chat],
        };
      }
      return route.fulfill({
        json: {
          version: state.version,
          available: [],
          task: codingAssigned
            ? {
                meta: {
                  task_id: "ct-01",
                  title: "Tính tổng hai số",
                  language: "python",
                  difficulty: "easy",
                  est_minutes: 5,
                },
                statement: "Viết hàm sum_two(a, b) trả về tổng hai số.",
                starter: "def sum_two(a, b):\n    return a + b\n",
                tests: [{ id: "t1", input: [1, 2], expected: 3 }],
              }
            : null,
          public: codingSubmitted
            ? { passed: 1, failed: 0, errors: 0, timeout: 0, runtime_ms: 12 }
            : null,
          hidden_passed: codingSubmitted ? 1 : null,
          question_index: state.coding_explain_index,
          question: state.coding_explain_prompt,
          completed: state.coding_completed,
        },
      });
    }

    if (url.endsWith("/coding/run")) {
      return route.fulfill({
        json: { passed: 1, failed: 0, errors: 0, timeout: 0, runtime_ms: 12 },
      });
    }

    if (url.endsWith("/coding/submit")) {
      codingSubmitted = true;
      const invite = chat.find((m) => m.kind === "coding_invite");
      if (invite) invite.coding_status = "submitted";
      chat.push(
        {
          id: `msg-${chat.length + 1}`,
          role: "assistant",
          kind: "coding_result",
          text: "Đã nộp **Tính tổng hai số** (python). Kiểm thử công khai: 1 đạt, 0 sai, 0 lỗi, 0 quá giờ (12 ms).",
          at: 1735000200,
        },
        {
          id: `msg-${chat.length + 2}`,
          role: "assistant",
          kind: "coding_explain_prompt",
          text: "Giải thích mã nguồn (1/3):\nĐộ phức tạp thời gian của hàm là bao nhiêu?",
          at: 1735000201,
        },
      );
      state = {
        ...state,
        version: (state.version as number) + 1,
        coding_active: true,
        coding_explain_index: 1,
        coding_explain_prompt: "Độ phức tạp thời gian của hàm là bao nhiêu?",
        chat: [...chat],
      };
      return route.fulfill({
        json: {
          version: state.version,
          task: null,
          public: { passed: 1, failed: 0, errors: 0, timeout: 0, runtime_ms: 12 },
          hidden_passed: 1,
          question_index: 1,
          question: state.coding_explain_prompt,
          completed: false,
        },
      });
    }

    if (url.endsWith("/coding/explain")) {
      const body = route.request().postDataJSON();
      chat.push({
        id: `msg-${chat.length + 1}`,
        role: "user",
        kind: "coding_explain_answer",
        text: body.answer,
        at: 1735000220,
      });
      const invite = chat.find((m) => m.kind === "coding_invite");
      if (invite) invite.coding_status = "completed";
      chat.push({
        id: `msg-${chat.length + 1}`,
        role: "assistant",
        kind: "wrap_up_offer",
        text: "Buổi phỏng vấn vẫn còn khoảng 10 phút. Bạn có muốn thử thêm 1 câu mức cơ bản không?",
        at: 1735000221,
      });
      state = {
        ...state,
        version: (state.version as number) + 1,
        phase: "wrap_up_offer",
        turn: 5,
        coding_active: false,
        coding_completed: true,
        coding_explain_index: null,
        coding_explain_prompt: null,
        chat: [...chat],
      };
      return route.fulfill({ json: { version: state.version, completed: true } });
    }

    if (method === "GET") {
      return route.fulfill({ json: state });
    }

    const body = route.request().postDataJSON();
    if (url.endsWith("/answers")) {
      chat.push({
        id: `msg-${chat.length + 1}`,
        role: "user",
        kind: "answer",
        text: body.answer,
        at: 1735000030,
      });

      if (body.turn === 1) {
        chat.push({
          id: `msg-${chat.length + 1}`,
          role: "assistant",
          kind: "question",
          text: `Tuyệt vời, mình bắt đầu ngay nhé.\n\n${q1Text}`,
          at: 1735000031,
        });
        state = {
          ...state,
          version: (state.version as number) + 1,
          phase: "interview",
          turn: 2,
          can_skip: true,
          chat: [...chat],
        };
        return route.fulfill({ json: state });
      }
      if (body.turn === 2) {
        chat.push({
          id: `msg-${chat.length + 1}`,
          role: "assistant",
          kind: "follow_up",
          text: "Nếu hai request có cùng idempotency key đến đồng thời thì bạn khóa ở tầng nào?",
          referenced_answer_span: "idempotency key",
          at: 1735000060,
        });
        state = {
          ...state,
          version: (state.version as number) + 1,
          turn: 3,
          follow_ups: 1,
          chat: [...chat],
        };
        return route.fulfill({ json: state });
      }
      if (body.turn === 3) {
        chat.push({
          id: `msg-${chat.length + 1}`,
          role: "assistant",
          kind: "question",
          text: `Cảm ơn bạn.\n\n${q2Text}`,
          at: 1735000090,
        });
        state = {
          ...state,
          version: (state.version as number) + 1,
          turn: 4,
          follow_ups: 0,
          chat: [...chat],
        };
        return route.fulfill({ json: state });
      }
      if (body.turn === 4) {
        chat.push({
          id: `msg-${chat.length + 1}`,
          role: "assistant",
          kind: "coding_invite",
          text: "Bạn đã hoàn thành phần hỏi đáp. Hãy nhấn vào **Bài tập code** bên dưới nhé.",
          coding_status: "pending",
          at: 1735000120,
        });
        state = {
          ...state,
          version: (state.version as number) + 1,
          phase: "coding",
          turn: null,
          can_skip: false,
          coding_pending: true,
          chat: [...chat],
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
        turn: 5,
        resume_until: null,
      };
      return route.fulfill({ json: state });
    }
    if (url.endsWith("/end")) {
      state = {
        ...state,
        version: (state.version as number) + 1,
        phase: "ended",
        status: "ended",
        turn: null,
        total_questions: 2,
        remaining_seconds: 0,
        section_remaining_seconds: 0,
        decision: {
          action: "end",
          reason: "candidate_ended",
          utterance: "Cảm ơn bạn đã tham gia. Buổi phỏng vấn đã kết thúc.",
          referenced_answer_span: null,
        },
        transcript: [
          {
            turn: 1,
            at: 1735000060,
            competency_id: "backend.api_design",
            question_id: "backend.api.01",
            prompt: q1Text,
            answer: "Tôi dùng idempotency key để chống trùng lặp.",
            guard: "clean",
          },
        ],
      };
      return route.fulfill({ json: state });
    }
    return route.continue();
  });

  await page.goto("/practice?session=11111111-1111-1111-1111-111111111111");

  // No manual section navigator, no pinned question card, no question roadmap during live interview!
  await expect(page.locator(".interview-nav")).toHaveCount(0);
  await expect(page.locator(".interview-pinned")).toHaveCount(0);
  await expect(page.getByText("AI Interviewer", { exact: true })).toBeVisible();
  await expect(page.getByText("Chào hỏi")).toBeVisible();
  await expect(page.getByRole("button", { name: "Bỏ qua câu này" })).toHaveCount(0);

  // Greeting turn -> enters Question 1
  await page.getByLabel("Câu trả lời").fill("Em sẵn sàng");
  await page.getByRole("button", { name: "Gửi" }).click();
  await expect(page.getByText(q1Text)).toBeVisible();
  await expect(page.getByText("Phỏng vấn trực tiếp", { exact: true })).toBeVisible();

  // Voice STT appends Vietnamese speech and triggers grounded follow-up
  await page.getByRole("button", { name: "Bật nhập bằng giọng nói" }).click();
  await expect(page.getByLabel("Câu trả lời")).toHaveValue(/idempotency key/);
  await page.getByRole("button", { name: "Gửi" }).click();
  await expect(page.getByText("Hỏi đào sâu")).toBeVisible();
  await expect(page.locator(".interview-quote")).toContainText("idempotency key");

  // Answer follow-up -> moves to Q2
  await page.getByLabel("Câu trả lời").fill("Tôi dùng unique constraint trên PostgreSQL.");
  await page.getByRole("button", { name: "Gửi" }).click();
  await expect(page.getByText(q2Text)).toBeVisible();

  // Skip Q2 -> AI sends bold "Bài tập code" card in chat
  await page.getByRole("button", { name: "Bỏ qua câu này" }).click();
  await page.getByRole("button", { name: "Xác nhận bỏ qua" }).click();
  const codingCard = page.locator(".chat-coding-card");
  await expect(codingCard).toContainText("Bài tập code");

  // Click bold "Bài tập code" -> opens compact coding modal, runs & submits, closes modal
  await codingCard.click();
  const dialog = page.locator("dialog.chat-coding-dialog");
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText("Tính tổng hai số");
  await dialog.getByRole("button", { name: "Chạy thử" }).click();
  await expect(dialog).toContainText("1 đạt");
  await dialog.getByRole("button", { name: "Nộp bài" }).click();
  await dialog.getByRole("button", { name: "Xác nhận nộp bài" }).click();
  await expect(dialog).toHaveCount(0);

  // Code explanation question appears right in chat stream
  await expect(page.getByText(/Giải thích mã nguồn \(1\/3\)/)).toBeVisible();
  await page.getByLabel("Câu trả lời").fill("Độ phức tạp thời gian là O(1).");
  await page.getByRole("button", { name: "Gửi" }).click();

  // Recovery quick reply chips appear after coding completes with leftover time
  await expect(
    page.getByRole("button", { name: "Có, thử thêm câu cơ bản" }),
  ).toBeVisible();

  // Pause & resume
  await page.getByRole("button", { name: "Tạm dừng" }).click();
  await expect(page.getByText("Buổi phỏng vấn đang tạm dừng")).toBeVisible();
  await page.getByRole("button", { name: "Tiếp tục phỏng vấn" }).click();

  // Mobile 390px overflow check
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();

  // End early -> transitions to Evaluation + History review
  await page.getByRole("button", { name: "Kết thúc", exact: true }).click();
  await page.getByRole("button", { name: "Kết thúc và chấm điểm" }).click();
  await expect(page.getByText("Buổi phỏng vấn đã kết thúc")).toBeVisible();
  await expect(page.getByRole("button", { name: "Chấm theo rubric" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Chấm bằng hội đồng" })).toBeVisible();
});

test("candidate configures profile interview sending redacted CV and JD without free-order section switching", async ({
  page,
}) => {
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
          role_reason: "JD yêu cầu REST API và SQL.",
          role_quote: "REST API, SQL",
          level: "junior",
          detected_level_label: "Junior",
          level_source: "experience",
          level_mismatch: false,
          level_reason: "JD yêu cầu 1–2 năm kinh nghiệm.",
          level_quote: "1-2 năm kinh nghiệm",
          injection_detected: false,
          available_roles: ["backend", "frontend"],
        },
        redacted_cv_text: "Built FastAPI order service with PostgreSQL",
        redacted_fields: [],
        cv_injection_detected: false,
        cv_char_count: 43,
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
    const codingEnabled = Boolean(body.coding?.enabled);
    const codingMin = codingEnabled ? (body.coding?.minutes ?? 5) : 0;
    const oral = Math.max(0, body.request.duration_min - codingMin);
    return route.fulfill({
      json: {
        role: "backend",
        level: "junior",
        total_duration_min: body.request.duration_min,
        oral_duration_min: oral,
        total_questions: 4,
        can_start: true,
        sections: [
          {
            competency_id: "backend.api_design",
            name: "Thiết kế API",
            question_count: 2,
            time_budget_min: Math.floor(oral / 2),
            gap_to_probe: true,
          },
          {
            competency_id: "backend.database",
            name: "Cơ sở dữ liệu",
            question_count: 2,
            time_budget_min: oral - Math.floor(oral / 2),
            gap_to_probe: false,
          },
        ],
        uncovered_competencies: [],
        warnings: [],
        coding: {
          enabled: codingEnabled,
          difficulty: body.coding?.difficulty ?? "easy",
          allocated_minutes: codingMin,
          eligible_count: 5,
          options: [
            { difficulty: "easy", task_count: 5, default_minutes: 5 },
            { difficulty: "medium", task_count: 3, default_minutes: 10 },
            { difficulty: "hard", task_count: 0, default_minutes: 15 },
          ],
        },
      },
    });
  });

  const sessionId = "22222222-2222-2222-2222-222222222222";
  const activeSession = {
    session_id: sessionId,
    version: 0,
    consent_at: 1735000000,
    phase: "intro",
    status: "active",
    turn: 1,
    can_skip: false,
    coding_active: false,
    coding_enabled: true,
    coding_completed: false,
    coding_pending: false,
    coding_budget_min: 5,
    coding_difficulty: "easy",
    remaining_seconds: 1800,
    section_remaining_seconds: 1800,
    resume_until: null,
    sections: [],
    chat: [
      {
        id: "msg-1",
        role: "assistant",
        kind: "greeting",
        text: "Xin chào! Bạn sẵn sàng bắt đầu buổi phỏng vấn chưa?",
        at: 1735000000,
      },
    ],
    decision: {
      action: "start",
      reason: "greeting",
      utterance: "Xin chào! Bạn sẵn sàng bắt đầu buổi phỏng vấn chưa?",
      referenced_answer_span: null,
    },
    transcript: [],
  };

  await page.route("**/api/practice/start", (route) => {
    lastStartBody = route.request().postDataJSON();
    return route.fulfill({ status: 201, json: activeSession });
  });
  await page.route("**/api/interviews/**", (route) =>
    route.fulfill({ json: activeSession }),
  );

  await page.goto("/practice");
  await page
    .locator("#jd")
    .fill("Backend Developer REST API, SQL (1-2 năm kinh nghiệm)");
  await page.locator("#cv").setInputFiles({
    name: "cv.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.from("sample"),
  });
  await page.getByRole("button", { name: "Tiếp tục xác nhận" }).click();
  await page.getByRole("button", { name: "Bắt đầu" }).click();

  await page.getByRole("switch", { name: "Bật hoặc tắt bài lập trình" }).click();
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Bắt đầu phỏng vấn" }).click();
  await expect(page).toHaveURL(new RegExp(sessionId));

  // Verify full redacted CV text and JD text were sent to backend for search_cv_jd tool.
  expect(lastStartBody).toMatchObject({
    coding: { enabled: true, difficulty: "easy" },
    request: {
      cv_text: "Built FastAPI order service with PostgreSQL",
      jd_text: "Backend Developer REST API, SQL (1-2 năm kinh nghiệm)",
    },
  });
  // Live session renders centered chatbot without section switcher.
  await expect(page.locator(".interview-nav")).toHaveCount(0);
  await expect(
    page.getByText("Xin chào! Bạn sẵn sàng bắt đầu buổi phỏng vấn chưa?"),
  ).toBeVisible();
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
