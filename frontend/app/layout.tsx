import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = { title: "DataMate", description: "Ask questions about a CSV or Excel file" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
