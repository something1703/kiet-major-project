import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import { AuthProvider } from "@/lib/auth/AuthProvider";
import "./globals.css";

// next/font downloads Inter at build time and serves it from our own host: no request to Google from the browser.
const inter = Inter({ variable: "--font-inter", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "KIET Projects", template: "%s | KIET Projects" },
  description: "Major and Mini Projects at KIET Deemed to be University.",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  themeColor: "#0f2e4d",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${inter.variable} antialiased`}>
      <body className="min-h-screen font-sans">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
