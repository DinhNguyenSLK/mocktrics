export type SavedCV = {
  cv_id: string;
  title: string;
  filename: string | null;
  format: "pdf" | "docx" | "text";
  size_bytes: number;
  has_file: boolean;
  content_text: string;
  char_count: number;
  created_at: number;
  updated_at: number;
};

export type SavedJob = {
  job_id: string;
  title: string;
  company: string;
  role: "backend" | "frontend";
  target_level: "intern" | "junior";
  filename: string;
  format: "pdf" | "txt";
  size_bytes: number;
  has_file: boolean;
  jd_text: string;
  created_at: number;
  updated_at: number;
};

export type LibraryView = {
  cvs: SavedCV[];
  jobs: SavedJob[];
  retention_days: number;
};

export function encodeFileBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("Không thể đọc tệp đã chọn."));
    reader.onload = () => {
      const value = String(reader.result ?? "");
      const idx = value.indexOf(",");
      resolve(idx >= 0 ? value.slice(idx + 1) : value);
    };
    reader.readAsDataURL(file);
  });
}

export function formatFileSize(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function stemFromFilename(name: string): string {
  return name.replace(/\.[^.]+$/, "").trim();
}

export function cvFileUrl(cvId: string): string {
  return `/api/profiles/cvs/${encodeURIComponent(cvId)}/file`;
}

export function jobFileUrl(jobId: string): string {
  return `/api/profiles/jobs/${encodeURIComponent(jobId)}/file`;
}

export async function downloadVaultFile(
  url: string,
  filename: string,
): Promise<void> {
  const response = await fetch(url, { cache: "no-store" });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(payload?.detail ?? "Không thể tải tệp xuống.");
  }
  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1500);
}
