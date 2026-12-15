import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./style.css";
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/jetbrains-mono/400.css";
export const metadata: Metadata = {
  title: "Engram",
  description: "Intelligence through experience.",
};
export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
