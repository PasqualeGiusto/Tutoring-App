import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Regents Tutor",
  description: "AI-tutored Regents Algebra I crash course",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
