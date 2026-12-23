"use client";
import { useState, FormEvent } from "react";
import { FileText, ScanSearch } from "lucide-react";
import { api, message } from "@/lib/api";
import { Profile, Results } from "./results";

type Target = { role: string | null; target_level: string | null };
function encode(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = () => reject(new Error("Không thể đọc CV."));
    reader.readAsDataURL(file);
  });
}

export default function Profiles() {
  const [missing, setMissing] = useState<Target>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Profile>();
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const file = data.get("cv") as File;
    const format = file.name.split(".").pop()?.toLowerCase();
    setError("");
    setResult(undefined);
    if (
      !file.size ||
      file.size > 5 * 1024 * 1024 ||
      !["pdf", "docx"].includes(format ?? "")
    ) {
      setError("Hãy chọn CV dạng PDF hoặc DOCX tối đa 5 MB.");
      return;
    }
    setBusy(true);
    try {
      const job = {
        jd: data.get("jd"),
        role: data.get("role"),
        target_level: data.get("target_level"),
      };
      const target = await api<Target>("profiles/target", "POST", job);
      if (!target.role || !target.target_level) {
        setMissing(target);
        return;
      }
      const profile = await api<Profile>("profiles", "POST", {
        ...job,
        ...target,
        format,
        cv: await encode(file),
      });
      setResult(profile);
      form.reset();
      setMissing(undefined);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="heading">
        <div>
          <h1>Phân tích JD & CV</h1>
          <p>
            Đối chiếu yêu cầu tuyển dụng với bằng chứng trong CV để chuẩn bị
            phỏng vấn.
          </p>
        </div>
      </div>
      {result ? (
        <Results profile={result} clear={() => setResult(undefined)} />
      ) : (
        <form onSubmit={submit}>
          <fieldset
            disabled={busy}
            className="grid gap-5 lg:grid-cols-[1.5fr_1fr]"
          >
            <section className="panel stack">
              <label htmlFor="jd">Mô tả công việc (JD)</label>
              <textarea
                className="w-full min-h-72 resize-y rounded-xl border border-slate-300 p-4 outline-teal-700"
                id="jd"
                name="jd"
                required
                maxLength={20000}
                placeholder="Dán mô tả công việc, kỹ năng yêu cầu và kinh nghiệm mong đợi…"
                onChange={() => setMissing(undefined)}
              />
              {missing ? (
                <div className="stack" role="status">
                  <p>
                    JD chưa rõ thông tin. Vui lòng xác nhận trước khi tiếp tục.
                  </p>
                  {!missing.role && (
                    <label>
                      Vị trí
                      <select name="role" required defaultValue="">
                        <option value="">Chọn vị trí</option>
                        <option value="backend">Backend</option>
                        <option value="frontend">Frontend</option>
                      </select>
                    </label>
                  )}
                  {!missing.target_level && (
                    <label>
                      Cấp độ
                      <select name="target_level" required defaultValue="">
                        <option value="">Chọn cấp độ</option>
                        <option value="intern">Intern</option>
                        <option value="junior">Junior</option>
                      </select>
                    </label>
                  )}
                </div>
              ) : (
                <p className="muted">
                  Tự nhận diện Backend hoặc Frontend ở cấp Intern hoặc Junior từ
                  JD.
                </p>
              )}
            </section>
            <section className="panel stack self-start">
              <label htmlFor="cv">CV ứng viên</label>
              <div className="rounded-xl border border-dashed border-teal-600/50 bg-teal-50/50 p-5 text-center">
                <FileText className="mx-auto mb-3 text-teal-700" size={32} />
                <input
                  type="file"
                  className="file:cursor-pointer file:mr-2 file:font-semibold file:text-teal-800"
                  id="cv"
                  name="cv"
                  required
                  accept=".pdf,.docx"
                />
                <p className="muted mt-3">
                  PDF hoặc DOCX có văn bản · Tối đa 5 MB, 20 trang
                </p>
              </div>
              <p className="muted">
                Chỉ dùng dữ liệu được phép xử lý. Hệ thống che thông tin cá nhân
                trên máy trước khi gửi văn bản qua 9Router. Mocktrics không lưu
                hồ sơ.
              </p>
              {error && <p role="alert">{error}</p>}
              <button className="primary w-full" disabled={busy}>
                <ScanSearch size={18} />
                {busy
                  ? "Đang xử lý…"
                  : missing
                    ? "Xác nhận và phân tích"
                    : "Phân tích hồ sơ"}
              </button>
            </section>
          </fieldset>
        </form>
      )}
    </>
  );
}
