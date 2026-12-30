"use client";
import { useState, useEffect } from "react";
import { Users, SquarePen, LockKeyhole, LockKeyholeOpen } from "lucide-react";
import { Candidate, api, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { Editor, type Action } from "@/components/candidate-editor";

export function CandidatesPanel({ embedded = false }: { embedded?: boolean }) {
  const { user } = useWorkspace();
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<Candidate[]>();
  const [action, setAction] = useState<Action>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const admin = user.role === "admin";
  async function load() {
    setError("");
    try {
      setRows(await api<Candidate[]>("admin/candidates"));
    } catch (e) {
      setError(message(e));
    }
  }
  useEffect(() => {
    if (admin) void load();
  }, [admin]);
  if (!admin) return <p role="alert">Bạn không có quyền quản lý tài khoản.</p>;
  const needle = query.trim().toLowerCase();
  const matches =
    rows?.filter(({ name, email }) =>
      [name, email].some((value) => value.toLowerCase().includes(needle)),
    ) ?? [];
  function open(a: Action) {
    setNotice("");
    setAction(a);
  }
  return (
    <>
      {!embedded && (
        <section className="heading">
          <div>
            <h1>Người luyện tập</h1>
            <p>Tìm kiếm, đổi tên và quản lý quyền truy cập tài khoản.</p>
          </div>
        </section>
      )}
      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {error ? (
        <p role="alert">
          {error}{" "}
          <button className="link" onClick={load}>
            Thử lại
          </button>
        </p>
      ) : !rows ? (
        <p>Đang tải…</p>
      ) : (
        <section className="panel">
          <h2>Tài khoản ứng viên ({matches.length})</h2>
          <input
            className="my-4"
            type="search"
            aria-label="Tìm người luyện tập"
            placeholder="Tìm theo tên hoặc email"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {!matches.length ? (
            <div className="empty">
              <Users className="mx-auto mb-4" size={32} />
              <h3>
                {rows.length
                  ? "Không tìm thấy tài khoản"
                  : "Chưa có người luyện tập"}
              </h3>
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Thành viên</th>
                    <th>Trạng thái</th>
                    <th>Ngày tạo</th>
                    <th>Đăng nhập gần nhất</th>
                    <th>Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {matches.map((member) => (
                    <tr key={member.id}>
                      <td>
                        <b>{member.name}</b>
                        <div className="muted">{member.email}</div>
                      </td>
                      <td>
                        <span
                          className={
                            member.active ? "tag backend" : "tag locked"
                          }
                        >
                          {member.active ? "Hoạt động" : "Đã khóa"}
                        </span>
                      </td>
                      <td>
                        {new Date(member.created_at).toLocaleDateString(
                          "vi-VN",
                        )}
                      </td>
                      <td>
                        {member.last_login
                          ? new Date(member.last_login).toLocaleString("vi-VN")
                          : "Chưa đăng nhập"}
                      </td>
                      <td>
                        <div className="flex gap-1">
                          {(
                            [
                              ["edit", "Đổi tên", SquarePen],
                              [
                                "toggle",
                                member.active ? "Khóa" : "Mở khóa",
                                member.active ? LockKeyhole : LockKeyholeOpen,
                              ],
                            ] as const
                          ).map(([kind, label, Icon]) => (
                            <button
                              key={kind}
                              className="icon"
                              aria-label={label + " " + member.email}
                              title={label}
                              onClick={() => open({ kind, user: member })}
                            >
                              <Icon size={17} />
                            </button>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
      {action && (
        <Editor
          action={action}
          close={() => setAction(undefined)}
          saved={() => {
            setNotice("Đã lưu thay đổi.");
            setAction(undefined);
            void load();
          }}
        />
      )}
    </>
  );
}
