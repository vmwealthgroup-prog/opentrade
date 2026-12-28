import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "VM VIRA ALGO | Market Intelligence",
  description: "NSE F&O research scanner powered by Yahoo Finance data.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}