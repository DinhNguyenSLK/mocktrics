"use client";
import { useEffect, useState } from "react";
import { Plus, RefreshCw } from "lucide-react";
import { api, message } from "@/lib/api";
import { Modal } from "@/components/controls";
import { choices, Review } from "./review";

type Job = {
  id: string;
  title: string;
  description: string;
  role: string;
  level: string;
  duration_min: number;
  is_open: boolean;
};
type Candidate = {
  id: string;
  job_id: string;
  name: string;
  email: string;
  status: string;
  expires_at: string | null;
  decision: string | null;
};
type Event = {
  target: string;
  actor: string | null;
  occurred_at: string;
  event: string;
  decision: string | null;
  note: string | null;
  disagreed: boolean | null;
};
type Data = {
  jobs: Job[];
  applications: Candidate[];
  events: Event[];
  pending: number;
  more: boolean;
};
const labels: Record<string, string> = {
  new: "Mới",
  invited: "Đã mời",
  expired: "Hết hạn",
  active: "Đang làm bài",
  completed: "Đã hoàn thành",
  awaiting_human_decision: "Chờ quyết định",
  decided: "Đã quyết định",
  denied: "Từ chối quyền quyết định",
  created: "Tạo tin",
  opened: "Mở lại tin",
  closed: "Đóng tin",
  started: "Bắt đầu phỏng vấn",
  applied: "Thêm ứng viên",
};
const date = (value: string) => new Date(value).toLocaleString("vi-VN");
const card =
  "bg-white rounded-2xl p-5 border border-slate-200 min-w-0 wrap-anywhere";
const status = (item: Candidate) =>
  item.decision ? choices[item.decision] : labels[item.status];

function History({ events }: { events: Event[] }) {
  return (
    <details className={card}>
      <summary className="cursor-pointer font-semibold">
        Nhật ký ({events.length})
      </summary>
      {events.map((e, i) => (
        <article className="mt-4 border-t border-slate-100 pt-3" key={i}>
          <strong>
            {labels[e.event]} {e.decision && " · " + choices[e.decision]}
          </strong>
          <p className="muted text-xs">
            {date(e.occurred_at)} · {e.actor ?? "Phiên khách"}
          </p>
          {e.note && <p>{e.note}</p>}
          {e.disagreed !== null && (
            <p className="muted">
              {e.disagreed ? "Khác" : "Phù hợp với"} mức đánh giá
            </p>
          )}
        </article>
      ))}
    </details>
  );
}

function Fields({ job }: { job: boolean }) {
  if (!job)
    return (
      <>
        <label>
          Họ tên
          <input name="name" maxLength={100} required />
        </label>
        <label>
          Email
          <input type="email" name="email" required />
        </label>
      </>
    );
  return (
    <>
      <label>
        Tiêu đề
        <input name="title" required maxLength={100} />
      </label>
      <label>
        Mô tả công việc
        <textarea
          className="rounded-lg border border-slate-300 p-3"
          rows={4}
          name="description"
          required
        />
      </label>
      <div className="grid grid-cols-2 gap-3">
        <label>
          Vị trí
          <select name="role">
            <option value="backend">Backend</option>
            <option value="frontend">Frontend</option>
          </select>
        </label>
        <label>
          Cấp độ
          <select name="level">
            <option value="intern">Intern</option>
            <option value="junior">Junior</option>
          </select>
        </label>
      </div>
      <label>
        Thời lượng phỏng vấn (phút)
        <input type="number" min="1" name="duration_min" required />
      </label>
    </>
  );
}

type Run = (action?: () => Promise<void>) => Promise<void>;

function JobPanel({
  job,
  data,
  changeJob,
  run,
  candidates,
  person,
  choose,
  add,
  query,
  setQuery,
  search,
}: {
  job: Job;
  data: Data;
  changeJob: (id: string) => void;
  run: Run;
  candidates: Candidate[];
  person: string;
  choose: (id: string) => void;
  add: () => void;
  query: string;
  setQuery: (value: string) => void;
  search: () => void;
}) {
  return (
    <>
      {" "}
      <section className={card + " stack"}>
        <label>
          Tin tuyển dụng
          <select value={job.id} onChange={(e) => changeJob(e.target.value)}>
            {data.jobs.map((j) => (
              <option key={j.id} value={j.id}>
                {j.title} · {j.is_open ? "Đang mở" : "Đã đóng"}
              </option>
            ))}
          </select>
        </label>
        <div>
          <h2 className="capitalize">
            {job.role} · {job.level}
          </h2>
          <p className="muted">Phỏng vấn văn bản · {job.duration_min} phút</p>
        </div>
        <details>
          <summary className="cursor-pointer">Mô tả công việc</summary>
          <p className="whitespace-pre-wrap">{job.description}</p>
        </details>
        <button
          className="secondary"
          onClick={() =>
            run(async () => {
              await api("jobs/" + job.id, "PATCH", {
                is_open: !job.is_open,
              });
            })
          }
        >
          {job.is_open ? "Đóng tin" : "Mở lại tin"}
        </button>
      </section>
      <section className={card + " stack"}>
        <h2>Ứng viên ({candidates.length})</h2>
        {job.is_open && (
          <button className="primary" onClick={add}>
            Thêm ứng viên
          </button>
        )}
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            search();
          }}
        >
          <input
            type="search"
            aria-label="Tìm ứng viên"
            placeholder="Tìm tên hoặc email"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button className="secondary">Tìm</button>
        </form>
        <div>
          {candidates.map((a) => (
            <button
              key={a.id}
              className={
                "w-full text-left p-3 rounded-lg hover:bg-slate-50 " +
                (a.id === person ? "bg-indigo-50 text-indigo-900" : "")
              }
              onClick={() => choose(a.id)}
            >
              <strong>{a.name}</strong>
              <p className="muted text-xs">{a.email}</p>
              <p className="mt-1 text-indigo-600">{status(a)}</p>
            </button>
          ))}
        </div>
      </section>
    </>
  );
}

function Profile({
  candidate,
  job,
  events,
  run,
}: {
  candidate: Candidate;
  job: Job;
  events: Event[];
  run: Run;
}) {
  const [link, setLink] = useState("");
  const [copyFailed, setCopyFailed] = useState(false);
  const path = "applications/" + candidate.id;
  return (
    <div className="stack min-w-0">
      <section className={card + " stack"}>
        <header>
          <p className="font-semibold text-indigo-600">{status(candidate)}</p>
          <h2>{candidate.name}</h2>
          <p className="muted">{candidate.email}</p>
        </header>
        {["new", "invited", "expired"].includes(candidate.status) && (
          <>
            {candidate.expires_at && (
              <p>Hạn bắt đầu · {date(candidate.expires_at)}</p>
            )}
            {job.is_open && (
              <form
                className="stack"
                onSubmit={(e) => {
                  e.preventDefault();
                  const expires_at = new Date(
                    String(new FormData(e.currentTarget).get("expiry")),
                  ).toISOString();
                  void run(async () =>
                    setLink(
                      await api<string>(path + "/invitation", "POST", {
                        expires_at,
                      }),
                    ),
                  );
                }}
              >
                <label>
                  Hạn bắt đầu phỏng vấn
                  <input type="datetime-local" required name="expiry" />
                </label>
                <button className="primary">
                  {candidate.expires_at
                    ? "Cấp lại và vô hiệu hóa link cũ"
                    : "Tạo link mời"}
                </button>
              </form>
            )}
            {copyFailed && <p role="alert">Hãy sao chép thủ công.</p>}
            {link && (
              <label>
                Sao chép và gửi riêng cho ứng viên trước khi rời hồ sơ
                <input
                  readOnly
                  value={link}
                  onFocus={(e) => e.target.select()}
                />
                <button
                  className="secondary"
                  onClick={() =>
                    navigator.clipboard
                      .writeText(link)
                      .catch(() => setCopyFailed(true))
                  }
                >
                  Sao chép link
                </button>
              </label>
            )}
          </>
        )}
        {candidate.status === "active" && (
          <p>
            Ứng viên đang phỏng vấn. Tải lại sau khi phiên kết thúc để chấm.
          </p>
        )}
        {candidate.status === "completed" && (
          <div className="stack">
            <p>
              Chọn phương thức chấm một lần. Dịch vụ mô hình có thể tính phí.
            </p>
            {["single", "council"].map((source) => (
              <button
                key={source}
                className="secondary"
                onClick={() =>
                  run(async () => {
                    await api(path + "/report", "POST", { source });
                  })
                }
              >
                {source === "single"
                  ? "Chấm theo rubric"
                  : "Chấm bằng hội đồng"}
              </button>
            ))}
          </div>
        )}
        {["awaiting_human_decision", "decided"].includes(candidate.status) && (
          <Review
            path={path}
            pending={!candidate.decision}
            onSaved={() => run()}
          />
        )}
      </section>
      <History events={events} />
    </div>
  );
}

export default function Recruitment() {
  const [data, setData] = useState<Data>();
  const [jobId, selectJob] = useState("");
  const [person, selectPerson] = useState("");
  const [modal, setModal] = useState<"job" | "candidate">();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const job = data?.jobs.find((j) => j.id === jobId) ?? data?.jobs[0];
  const candidates =
    data?.applications.filter((a) => a.job_id === job?.id) ?? [];
  const candidate = candidates.find((a) => a.id === person);

  async function run(
    action?: () => Promise<void>,
    scope = { job: job?.id ?? "", page, search },
  ) {
    setError("");
    setBusy(true);
    try {
      await action?.();
      const params = new URLSearchParams();
      if (scope.job) params.set("job_id", scope.job);
      if (scope.page > 1) params.set("page", String(scope.page));
      if (scope.search) params.set("search", scope.search);
      const next = await api<Data>(
        "recruitment" + (params.size ? "?" + params : ""),
      );
      setData(next);
      selectJob(scope.job || next.jobs[0]?.id || "");
      setPage(scope.page);
      setSearch(scope.search);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    void run();
  }, []);
  function choose(id: string) {
    selectPerson(id);

    setError("");
  }
  function browse(id: string, page: number, search: string) {
    choose("");
    setQuery(search);
    void run(undefined, { job: id, page, search });
  }
  function save(form: HTMLFormElement) {
    const payload = Object.fromEntries(new FormData(form));
    const scope = { job: job?.id ?? "", page: 1, search: "" };
    void run(async () => {
      const id = await api<string>(
        modal === "job" ? "jobs" : "jobs/" + job?.id + "/applications",
        "POST",
        payload,
      );
      if (modal === "job") scope.job = id;
      choose(modal === "job" ? "" : id);
      setQuery("");
      setModal(undefined);
    }, scope);
  }
  return (
    <div className="stack">
      <header className="flex flex-wrap gap-4 items-center justify-between heading">
        <div>
          <h1>Tuyển dụng</h1>
          <p>
            {data?.jobs.filter((j) => j.is_open).length ?? 0} tin đang mở ·{" "}
            {data?.pending ?? 0} hồ sơ chờ quyết định
          </p>
        </div>
        <div className="flex gap-2">
          <button
            className="secondary"
            disabled={busy}
            onClick={() => run()}
            aria-label="Tải lại"
          >
            <RefreshCw size={17} />
          </button>
          <button
            className="primary"
            disabled={busy}
            onClick={() => setModal("job")}
          >
            <Plus size={18} />
            Tạo tin
          </button>
        </div>
      </header>
      {!modal && error && <p role="alert">{error}</p>}
      {busy && <p role="status">Đang xử lý…</p>}
      {data && !job && (
        <section className={card}>
          <h2>Chưa có tin tuyển dụng</h2>
          <p>Tạo tin để cấu hình bài phỏng vấn và thêm ứng viên.</p>
        </section>
      )}
      {job && data && (
        <fieldset
          disabled={busy}
          className="grid items-start gap-5 xl:grid-cols-[minmax(290px,1fr)_2fr] min-w-0"
        >
          <div className="stack min-w-0">
            <JobPanel
              job={job}
              data={data}
              changeJob={(id) => browse(id, 1, "")}
              run={run}
              candidates={candidates}
              person={person}
              choose={choose}
              add={() => setModal("candidate")}
              query={query}
              setQuery={setQuery}
              search={() => browse(job.id, 1, query)}
            />
            {(page > 1 || data.more) && (
              <div className="flex items-center justify-between">
                <button
                  className="secondary"
                  disabled={page === 1}
                  onClick={() => browse(job.id, page - 1, search)}
                >
                  Trước
                </button>
                <span>Trang {page}</span>
                <button
                  className="secondary"
                  disabled={!data.more}
                  onClick={() => browse(job.id, page + 1, search)}
                >
                  Sau
                </button>
              </div>
            )}
            <History events={data.events.filter((e) => e.target === job.id)} />
          </div>
          {candidate ? (
            <Profile
              key={person}
              candidate={candidate}
              job={job}
              events={data.events.filter((e) => e.target === person)}
              run={run}
            />
          ) : (
            <div className={card}>
              <h2>Hồ sơ ứng viên</h2>
              <p className="muted">
                Chọn ứng viên để quản lý lời mời, xem báo cáo và ghi quyết định.
              </p>
            </div>
          )}
        </fieldset>
      )}
      {modal && (
        <Modal
          title={modal === "job" ? "Tạo tin tuyển dụng" : "Thêm ứng viên"}
          close={() => {
            if (!busy) {
              setModal(undefined);
              setError("");
            }
          }}
        >
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              save(e.currentTarget);
            }}
          >
            <Fields job={modal === "job"} />
            {error && <p role="alert">{error}</p>}
            <button className="primary" disabled={busy}>
              {busy ? "Đang lưu…" : "Lưu"}
            </button>
          </form>
        </Modal>
      )}
    </div>
  );
}
