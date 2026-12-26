export type User = {
  id: string;
  name: string;
  email: string;
  role: "admin" | "candidate";
};
export type Candidate = Pick<User, "id" | "name" | "email"> & {
  active: boolean;
  version: number;
  created_at: string;
  last_login: string | null;
};
export const difficulties = { easy: "Dễ", medium: "Trung bình", hard: "Khó" };
export type Question = {
  question_id: string;
  role: "frontend" | "backend";
  competency_id: string;
  type: "technical" | "situational" | "behavioral";
  difficulty: keyof typeof difficulties;
  est_minutes: number;
  text: string;
  follow_up_hints: string[];
  topic?: string | null;
  requires_work_exp?: boolean;
};
export type Catalog = {
  questions: Question[];
  competencies: Record<string, string>;
};
export const types = {
  technical: "Kỹ thuật",
  situational: "Tình huống",
  behavioral: "Hành vi",
};
export function label(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}
export function message(e: unknown) {
  return e instanceof Error ? e.message : "Đã xảy ra lỗi.";
}
export async function api<T = void>(
  path: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const response = await fetch("/api/" + path, {
    method,
    cache: "no-store",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  }).catch(() => {
    throw new Error("Không thể kết nối đến máy chủ.");
  });
  if (!response.ok) {
    if (
      response.status === 401 &&
      !(path === "session" && method === "POST") &&
      location.pathname !== "/sign-in"
    )
      location.replace("/sign-in");
    const error = await response.json().catch(() => null);
    throw new Error(
      error?.detail ?? "Máy chủ chưa sẵn sàng. Vui lòng thử lại.",
    );
  }
  return response.status === 204 ? (undefined as T) : response.json();
}
