import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "Mocktrics · Luyện phỏng vấn kỹ thuật",
  description:
    "Luyện phỏng vấn theo vị trí, nhận phản hồi theo từng năng lực và theo dõi kết quả qua các phiên.",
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
