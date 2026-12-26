import type { Metadata, Viewport } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "DataMate | Ask your spreadsheet a question", template: "%s | DataMate" },
  description: "Ask questions about a CSV or Excel file in English, Hindi or Bengali. DataMate writes the code, runs it in a sandbox and shows its work.",
};
export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#121416" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* must run before the first paint, so it is a plain blocking script */}
        <script src="/theme.js" />
      </head>
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
