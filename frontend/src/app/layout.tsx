import type { Metadata } from "next";
import { Plus_Jakarta_Sans, JetBrains_Mono } from "next/font/google";
import "./globals.css";

const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-sans",
  weight: ["400", "500", "600", "700", "800"],
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  weight: ["400", "500", "600"],
});

export const metadata: Metadata = {
  title: "Twiggy Genie — AI Food Ordering",
  description: "Order food naturally with dietary & allergen safety enforced via MCP.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${jakarta.variable} ${jetbrainsMono.variable}`}>
      <body className="min-h-screen bg-[#FAF9F6] font-sans text-zinc-900 antialiased selection:bg-orange-100 selection:text-orange-900 dark:bg-zinc-950 dark:text-zinc-100 dark:selection:bg-orange-900/50 dark:selection:text-orange-100">
        {children}
      </body>
    </html>
  );
}
