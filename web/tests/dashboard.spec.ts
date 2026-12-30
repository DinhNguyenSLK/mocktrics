import { test, expect } from "@playwright/test";

test("candidate tracks dynamic score charts, edits and deletes long-term memory on dashboard", async ({
  page,
}) => {
  let memory: Record<string, unknown> | null = {
    candidate_id: "cand-10",
    target_role: "backend",
    target_level: "intern",
    weak_competencies: ["backend.api_design", "backend.database"],
    sessions: [
      {
        session_id: "s-1",
        date: "2026-12-12",
        role: "backend",
        scores: {
          "backend.api_design": 2.0,
          "backend.database": 2.5,
          "backend.system_design": 3.5,
        },
      },
      {
        session_id: "s-2",
        date: "2026-12-19",
        role: "backend",
        scores: {
          "backend.api_design": 3.0,
          "backend.database": 3.0,
          "backend.system_design": 4.0,
        },
      },
      {
        session_id: "s-3",
        date: "2026-12-26",
        role: "backend",
        scores: {
          "backend.api_design": 3.5,
          "backend.database": 3.5,
          "backend.system_design": 4.5,
        },
      },
    ],
    improvement_plans: {
      backend: [
        "Ưu tiên ôn Thiết kế API: bổ sung xử lý idempotency và mã lỗi chuẩn.",
        "Ôn Tối ưu Cơ sở dữ liệu: phân tích EXPLAIN ANALYZE cho truy vấn phức tạp.",
      ],
      frontend: ["Review state"],
    },
    updated_at: 1735180000,
    retention_until: 1742956000,
  };

  function buildDashboard() {
    const sessions = (memory?.sessions as Array<Record<string, unknown>>) ?? [];
    const role = (memory?.target_role as string) ?? "backend";
    const weak = (memory?.weak_competencies as string[]) ?? [];
    return {
      memory,
      retention_days: 90,
      total_sessions: sessions.length,
      graded_sessions: sessions.length,
      average_score: sessions.length ? 3.5 : null,
      score_delta: sessions.length >= 2 ? 0.5 : null,
      streak_days: sessions.length ? 3 : 0,
      longest_streak: sessions.length ? 5 : 0,
      sessions_this_week: sessions.length ? 2 : 0,
      weekly_frequency: [
        { label: "09/11", count: 0 },
        { label: "16/11", count: 1 },
        { label: "23/11", count: 1 },
        { label: "30/11", count: 2 },
        { label: "07/12", count: 1 },
        { label: "14/12", count: 2 },
        { label: "21/12", count: 3 },
        { label: "26/12", count: 2 },
      ],
      activity_days: Array.from({ length: 35 }, (_, i) => ({
        date: `2026-12-${String((i % 28) + 1).padStart(2, "0")}`,
        count: i % 5 === 0 ? 2 : i % 3 === 0 ? 1 : 0,
      })),
      session_trend: sessions.map((s) => {
        const vals = Object.values(s.scores as Record<string, number>);
        const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
        return {
          ...s,
          average_score: Number(avg.toFixed(2)),
        };
      }),
      competency_radar:
        role === "backend" && sessions.length
          ? [
              {
                competency_id: "backend.api_design",
                name: "Thiết kế API",
                latest_score: 3.5,
                previous_score: 3.0,
                is_weak: weak.includes("backend.api_design"),
                sessions_count: 3,
              },
              {
                competency_id: "backend.database",
                name: "Cơ sở dữ liệu",
                latest_score: 3.5,
                previous_score: 3.0,
                is_weak: weak.includes("backend.database"),
                sessions_count: 3,
              },
              {
                competency_id: "backend.system_design",
                name: "Thiết kế hệ thống",
                latest_score: 4.5,
                previous_score: 4.0,
                is_weak: false,
                sessions_count: 3,
              },
            ]
          : [],
      recent_sessions: [],
    };
  }

  await page.route("**/api/session", (route) =>
    route.fulfill({
      json: {
        id: "cand-10",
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
        "backend.system_design": "Thiết kế hệ thống",
        "frontend.component_design": "Thiết kế Component",
        "frontend.state_management": "Quản lý trạng thái",
      },
    }),
  );
  await page.route("**/api/practice/dashboard", (route) =>
    route.fulfill({ json: buildDashboard() }),
  );
  await page.route("**/api/practice/memory", (route) => {
    const method = route.request().method();
    if (method === "PUT") {
      const body = route.request().postDataJSON();
      memory = {
        ...(memory ?? {
          candidate_id: "cand-10",
          sessions: [],
          updated_at: 1735180000,
          retention_until: 1742956000,
        }),
        target_role: body.target_role,
        target_level: body.target_level,
        weak_competencies: [],
      };
      return route.fulfill({ json: { memory, retention_days: 90 } });
    }
    if (method === "DELETE") {
      memory = null;
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ json: { memory, retention_days: 90 } });
  });

  await page.goto("/dashboard");
  await expect(
    page.getByRole("heading", { name: /Chào mừng trở lại, Nguyễn Minh!/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("img", {
      name: /Ứng viên đang ngồi trước máy tính xách tay/,
    }),
  ).toBeVisible();
  await expect(
    page
      .getByRole("region", { name: "Chỉ số luyện tập tổng quan" })
      .getByText("3.5 / 5"),
  ).toBeVisible();
  await expect(page.getByText("Kỷ lục: 5 ngày")).toBeVisible();
  await expect(page.getByText("Tổng quan hiệu suất")).toBeVisible();
  await expect(page.getByText("Xu hướng điểm qua các phiên")).toBeVisible();
  await expect(page.getByText("Tiến độ học tập theo kỹ năng")).toBeVisible();
  await expect(page.getByText("Công việc tiếp theo")).toBeVisible();
  await expect(page.getByText("Gợi ý cho bạn")).toBeVisible();
  await page.getByRole("button", { name: "Radar năng lực" }).click();
  await expect(
    page.getByRole("img", { name: "Biểu đồ radar so sánh điểm các năng lực" }),
  ).toBeVisible();
  await expect(
    page.getByText("Nhịp độ 8 tuần & 35 ngày gần nhất"),
  ).toBeVisible();

  // Filter score trend chart by specific competency
  await page.getByRole("tab", { name: "Thiết kế API" }).click();
  await expect(
    page.getByRole("tab", { name: "Thiết kế API", selected: true }),
  ).toBeVisible();

  // Edit target role directly via header Mục tiêu pill
  await page.getByRole("button", { name: /Mục tiêu: Backend/ }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Vị trí mục tiêu").selectOption("frontend");
  await dialog.getByLabel("Cấp độ mục tiêu").selectOption("junior");
  await expect(dialog.locator("textarea, [aria-pressed]")).toHaveCount(0);
  const putReq = page.waitForRequest("**/api/practice/memory");
  await dialog.getByRole("button", { name: "Lưu thay đổi" }).click();
  expect((await putReq).postDataJSON()).toEqual({
    target_role: "frontend",
    target_level: "junior",
  });
  await expect(page.getByText("Mục tiêu: Frontend · Junior")).toBeVisible();
  await expect(page.getByText("Review state")).toBeVisible();

  // Mobile 390px responsiveness check
  await page.setViewportSize({ width: 390, height: 844 });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  ).toBeTruthy();

  // Delete personalization data via confirmation modal
  await page.getByRole("button", { name: "Xóa dữ liệu gợi ý" }).click();
  const delReq = page.waitForRequest(
    (req) =>
      req.url().endsWith("/api/practice/memory") && req.method() === "DELETE",
  );
  await page.getByRole("button", { name: "Xác nhận xóa" }).click();
  await delReq;
  await expect(
    page.getByRole("heading", { name: "Thiết lập mục tiêu luyện tập" }),
  ).toBeVisible();
});

test("cold-start dashboard displays unlock trend guide and 5-competency role roadmap", async ({
  page,
}) => {
  await page.route("**/api/session", (route) =>
    route.fulfill({
      json: {
        id: "cand-cold",
        name: "cr7",
        email: "cr7@example.org",
        role: "candidate",
      },
    }),
  );
  await page.route("**/api/competencies", (route) =>
    route.fulfill({
      json: {
        "backend.programming_fundamentals": "Lập trình nền tảng & CTDL",
        "backend.api_design": "Thiết kế và Phát triển API",
        "backend.database": "Thiết kế và Tối ưu Cơ sở dữ liệu",
        "backend.system_design": "Thiết kế hệ thống và Kiến trúc",
        "backend.communication_collaboration": "Giao tiếp kỹ thuật & STAR",
      },
    }),
  );
  await page.route("**/api/practice/dashboard", (route) =>
    route.fulfill({
      json: {
        memory: {
          candidate_id: "cand-cold",
          target_role: "backend",
          target_level: "intern",
          weak_competencies: ["backend.programming_fundamentals"],
          sessions: [
            {
              session_id: "s-1",
              date: "2026-12-26",
              role: "backend",
              scores: { "backend.programming_fundamentals": 2.0 },
            },
          ],
          improvement_plans: { backend: ["Ôn lại cấu trúc dữ liệu cơ bản."] },
          updated_at: 1735180000,
          retention_until: 1742956000,
        },
        retention_days: 90,
        total_sessions: 2,
        graded_sessions: 1,
        average_score: 2.0,
        score_delta: null,
        streak_days: 1,
        longest_streak: 1,
        sessions_this_week: 2,
        weekly_frequency: Array.from({ length: 8 }, (_, i) => ({
          label: `0${i + 1}/12`,
          count: i === 7 ? 2 : 0,
        })),
        activity_days: Array.from({ length: 35 }, (_, i) => ({
          date: `2026-12-${String((i % 28) + 1).padStart(2, "0")}`,
          count: i === 34 ? 2 : 0,
        })),
        session_trend: [
          {
            session_id: "s-1",
            date: "2026-12-26",
            role: "backend",
            average_score: 2.0,
            scores: { "backend.programming_fundamentals": 2.0 },
          },
        ],
        competency_radar: [
          {
            competency_id: "backend.programming_fundamentals",
            name: "Lập trình nền tảng & CTDL",
            latest_score: 2.0,
            previous_score: null,
            is_weak: true,
            sessions_count: 1,
          },
        ],
        recent_sessions: [],
      },
    }),
  );

  await page.route("**/api/practice/memory", (route) =>
    route.fulfill({
      json: { memory: { target_role: "backend", target_level: "intern" } },
    }),
  );
  await page.goto("/dashboard");
  await expect(
    page.getByText(/AI gợi ý tập trung ôn Lập trình nền tảng & CTDL/),
  ).toBeVisible();
  await expect(
    page.getByText("Hoàn thành thêm 1 phiên nữa để mở khóa biểu đồ xu hướng"),
  ).toBeVisible();
  await expect(page.getByText("Lộ trình năng lực Backend")).toBeVisible();
  await expect(page.getByText("Chưa đánh giá")).toHaveCount(4);
  await expect(
    page.getByRole("link", { name: "Luyện", exact: true }),
  ).toHaveCount(4);
});

async function mockEndedSession(page: import("@playwright/test").Page) {
  await page.route("**/api/practice/memory", (route) =>
    route.fulfill({
      json: { memory: { target_role: "backend", target_level: "intern" } },
    }),
  );
  const sid = "33333333-3333-3333-3333-333333333333";
  await page.route("**/api/session", (route) =>
    route.fulfill({
      json: {
        id: "cand-10",
        name: "Nguyễn Minh",
        email: "minh@example.org",
        role: "candidate",
      },
    }),
  );
  await page.route("**/api/competencies", (route) =>
    route.fulfill({
      json: { "backend.communication_collaboration": "Giao tiếp kỹ thuật" },
    }),
  );
  await page.route(`**/api/interviews/${sid}`, (route) =>
    route.fulfill({
      json: {
        session_id: sid,
        version: 2,
        consent_at: 1735000000,
        status: "ended",
        turn: null,
        coding_active: false,
        remaining_seconds: 0,
        section_remaining_seconds: 0,
        resume_until: null,
        decision: {
          action: "end",
          reason: "completed",
          utterance: "Buổi phỏng vấn đã kết thúc.",
        },
        transcript: [
          {
            turn: 1,
            competency_id: "backend.communication_collaboration",
            question_id: "beh-1",
            prompt: "Kể về lần bạn giải quyết xung đột kỹ thuật trong nhóm.",
            answer:
              "Tôi viết bảng so sánh hai phương án API để cả nhóm thống nhất.",
            guard: "clean",
            decision: { action: "end", reason: "completed", utterance: "..." },
          },
        ],
      },
    }),
  );
  return sid;
}

for (const first of ["single", "council"] as const) {
  test(`switch saved reports after grading with ${first} first`, async ({
    page,
  }) => {
    const sid = await mockEndedSession(page);
    const other = first === "single" ? "council" : "single";
    const labels = { single: "Một giám khảo", council: "Hội đồng" };
    const saved = [first] as string[];
    const posts: string[] = [];
    await page.route(`**/api/practice/${sid}/feedback*`, (route) => {
      const source =
        new URL(route.request().url()).searchParams.get("source") ??
        (saved.includes("council") ? "council" : "single");
      if (!saved.includes(source)) return route.fulfill({ status: 404 });
      return route.fulfill({
        json: {
          source,
          available_sources: saved,
          strengths: [],
          clarification: [],
          scores: [],
          next_questions: {},
          improvement_plan: [`Plan ${source}`],
        },
      });
    });
    await page.route(`**/api/interviews/${sid}/*`, (route) => {
      posts.push(
        route.request().method() + " " + route.request().url().split("/").pop(),
      );
      if (posts.length === 1) {
        return route.fulfill({ status: 503, json: { detail: "Thử lại sau" } });
      }
      saved.push(other);
      return route.fulfill({ json: {} });
    });
    await page.goto(`/practice?session=${sid}`);
    const report = page.locator(".report-source");
    await expect(report).toHaveText(labels[first]);
    const grade = page.getByRole("button", {
      name: other === "single" ? "Chấm theo rubric" : "Chấm bằng hội đồng",
    });
    await grade.click({ timeout: 5000 });
    await expect(page.getByText("Thử lại sau")).toBeVisible();
    await expect(report).toHaveText(labels[first]);
    await grade.click();
    await expect(report).toHaveText(labels[other]);
    await expect(page.getByText(`Plan ${other}`)).toBeVisible();
    await page.reload();
    await expect(report).toHaveText(labels.council);
    await page
      .getByRole("button", { name: "Một giám khảo", exact: true })
      .click();
    await expect(report).toHaveText(labels.single);
    await expect(page.getByText("Plan single")).toBeVisible();
    await page.getByRole("button", { name: "Hội đồng", exact: true }).click();
    await expect(report).toHaveText(labels.council);
    const expected = other === "single" ? "POST grading" : "POST council";
    expect(posts).toEqual([expected, expected]);
  });
}

test("ended session renders grounded per-answer quotes, expected signals and STAR model answer", async ({
  page,
}) => {
  const sid = await mockEndedSession(page);
  await page.route(`**/api/practice/${sid}/feedback`, (route) =>
    route.fulfill({
      json: {
        source: "single",
        scores: [
          {
            competency: "backend.communication_collaboration",
            score: 3,
            review: false,
            turns: [1],
          },
        ],
        strengths: [],
        clarification: ["backend.communication_collaboration"],
        next_questions: {},
        weak_competencies: ["backend.communication_collaboration"],
        improvement_plan: [
          "Ưu tiên ôn Giao tiếp kỹ thuật: bổ sung kết quả đo lường theo khung STAR.",
        ],
        answers: [
          {
            question_id: "beh-1",
            competency_id: "backend.communication_collaboration",
            question_type: "behavioral",
            question_text:
              "Kể về lần bạn giải quyết xung đột kỹ thuật trong nhóm.",
            turns: [1],
            strengths: [
              {
                turn_id: 1,
                quote: "viết bảng so sánh hai phương án API",
                signal_id: "sig_action",
                note: "Thể hiện tinh thần trao đổi khách quan.",
              },
            ],
            missing: [
              {
                signal_id: "sig_result",
                signal_text: "Nêu rõ kết quả đo lường được và bài học rút ra",
                weight: "core",
              },
            ],
            sample_answer: "S/T/A/R mẫu",
            star_sample: {
              situation:
                "Nhóm tranh luận giữa REST và GraphQL trước ngày chốt sprint.",
              task: "Cần thống nhất kiến trúc phù hợp tiến độ và dễ bảo trì.",
              action:
                "Lập bảng so sánh tiêu chí, tổ chức họp 30 phút và thử nghiệm nhanh.",
              result:
                "Nhóm chốt giải pháp trong ngày, hoàn thành đúng hạn không phát sinh lỗi.",
            },
          },
          {
            question_id: "tech-2",
            competency_id: "backend.communication_collaboration",
            question_type: "technical",
            question_text: "Bạn ghi lại quyết định kỹ thuật như thế nào?",
            turns: [2],
            strengths: [],
            missing: [],
            sample_answer:
              "Tôi ghi lại bối cảnh, quyết định và các phương án đã cân nhắc.",
          },
        ],
      },
    }),
  );

  await page.goto(`/practice?session=${sid}`);
  await expect(page.getByText("Phản hồi chi tiết từng câu hỏi")).toBeVisible();
  await expect(page.getByText("Hành vi · Khung STAR")).toBeVisible();
  await expect(page.locator(".coach-quote")).toContainText(
    "viết bảng so sánh hai phương án API",
  );
  await expect(
    page.getByText("Nêu rõ kết quả đo lường được và bài học rút ra"),
  ).toBeVisible();
  const cards = page.locator(".coach-answer-card");
  const first = cards.first().getByRole("button", { name: /câu trả lời mẫu/ });
  const second = cards.nth(1).getByRole("button", { name: /câu trả lời mẫu/ });
  await expect(first).toHaveAttribute("aria-expanded", "false");
  await first.click();
  await expect(page.getByText("Situation · Bối cảnh")).toBeVisible();
  await expect(page.getByText("Result · Kết quả")).toBeVisible();
  await expect(second).toHaveAttribute("aria-expanded", "false");
  await second.press("Enter");
  const plain = page.getByText(/Tôi ghi lại bối cảnh/);
  await expect(plain).toBeVisible();
  await first.click();
  await expect(page.getByText("Situation · Bối cảnh")).toBeHidden();
  await expect(plain).toBeVisible();
  await expect(page).toHaveURL(`/practice?session=${sid}`);
});
