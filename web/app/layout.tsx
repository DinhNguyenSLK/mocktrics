import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "Mocktrics · Không gian tuyển dụng",
  description: "Quản lý kho câu hỏi phỏng vấn kỹ thuật.",
  robots: { index: false, follow: false },
};
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="vi">
      <body>{children}</body>
    </html>
  );
}
