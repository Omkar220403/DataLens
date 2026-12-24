import type { Metadata } from "next";
import "./globals.css";


export const metadata: Metadata = {
  title: "DataLens | Upload. Explore. Understand.",
  description: "Explore CSV datasets and understand your data without code.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-slate-50 text-slate-950 antialiased">{children}</body>
    </html>
  );
}
