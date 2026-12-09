import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans, Space_Grotesk } from "next/font/google";
import { AuthProvider } from "@/lib/auth/AuthProvider";
import "./globals.css";

// The fonts of InnoTech26. next/font downloads them at build time and serves them from our own host.
const bodyFont = Plus_Jakarta_Sans({ variable: "--font-body", subsets: ["latin"] });
const headingFont = Space_Grotesk({ variable: "--font-heading", subsets: ["latin"] });

export const metadata: Metadata = {
  title: { default: "KIET Projects", template: "%s | KIET Projects" },
  description: "Major and Mini Projects at KIET Deemed to be University.",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  themeColor: "#00304c",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${bodyFont.variable} ${headingFont.variable} antialiased`}>
      <body className="min-h-screen font-sans">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
