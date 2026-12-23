"use client";
import { useState, useEffect } from "react";
import {
  UserPlus,
  Users,
  SquarePen,
  KeyRound,
  LockKeyhole,
  LockKeyholeOpen,
} from "lucide-react";
import { Recruiter, api, message } from "@/lib/api";
import { useWorkspace } from "@/lib/workspace";
import { Editor, type Action } from "@/components/recruiter-editor";

export default function Recruiters() {
  const { user } = useWorkspace();
  const [rows, setRows] = useState<Recruiter[]>();
  const [action, setAction] = useState<Action>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const admin = user.role === "admin";
  async function load() {
    setError("");
    try {
      setRows(await api<Recruiter[]>("recruiters"));
    } catch (e) {
      setError(message(e));
    }
  }
  useEffect(() => {
    if (admin) void load();
  }, [admin]);
  if (!admin) return <p role="alert">Bạn không có quyền quản lý tài khoản.</p>;
  function open(a: Action) {
    setNotice("");
    setAction(a);
  }
  return (
    <>
      <section className="heading">
        <div>
          <h1>Quản lý Recruiter</h1>
          <p>Quản lý quyền truy cập của đội ngũ tuyển dụng.</p>
        </div>
        <button className="primary" onClick={() => open({ kind: "create" })}>
          <UserPlus size={17} />
          Thêm Recruiter
        </button>
      </section>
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
          <h2>Tài khoản ({rows.length})</h2>
          {!rows.length ? (
            <div className="empty">
              <Users className="mx-auto mb-4" size={32} />
              <h3>Chưa có Recruiter</h3>
              <p>Thêm thành viên đầu tiên để họ có thể sử dụng kho câu hỏi.</p>
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Thành viên</th>
                    <th>Trạng thái</th>
                    <th>Đăng nhập gần nhất</th>
                    <th>Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((user) => (
                    <tr key={user.id}>
                      <td>
                        <b>{user.name}</b>
                        <div className="muted">{user.email}</div>
                      </td>
                      <td>
                        <span
                          className={user.active ? "tag backend" : "tag locked"}
                        >
                          {user.active ? "Hoạt động" : "Đã khóa"}
                        </span>
                      </td>
                      <td>
                        {user.last_login
                          ? new Date(user.last_login).toLocaleString("vi-VN")
                          : "Chưa đăng nhập"}
                      </td>
                      <td>
                        <div className="flex gap-1">
                          {(
                            [
                              ["edit", "Đổi tên", SquarePen],
                              ["reset", "Đặt lại mật khẩu", KeyRound],
                              [
                                "toggle",
                                user.active ? "Khóa" : "Mở khóa",
                                user.active ? LockKeyhole : LockKeyholeOpen,
                              ],
                            ] as const
                          ).map(([kind, label, Icon]) => (
                            <button
                              key={kind}
                              className="icon"
                              aria-label={label + " " + user.email}
                              title={label}
                              onClick={() => open({ kind, user })}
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
