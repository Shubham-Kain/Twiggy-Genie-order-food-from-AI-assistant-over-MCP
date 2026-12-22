import Link from "next/link";
import { ArrowRight, CheckCircle2, Cpu, ShieldCheck, Sparkles, UtensilsCrossed } from "lucide-react";
import { ThemeToggle } from "@/components/ThemeToggle";

export default function HomePage() {
  return (
    <div className="relative min-h-screen overflow-hidden bg-[#FAF9F6] text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100">
      <div className="pointer-events-none absolute inset-x-0 -top-40 h-96 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-orange-200/45 via-amber-100/20 to-transparent dark:from-orange-950/40 dark:via-zinc-900/10" />

      <header className="relative mx-auto flex max-w-6xl items-center justify-between px-6 py-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-orange-500 to-orange-600 text-sm font-extrabold text-white shadow-md shadow-orange-500/20">
            TG
          </div>
          <div>
            <span className="text-lg font-bold tracking-tight text-zinc-900 dark:text-zinc-100">Twiggy Genie</span>
            <span className="ml-2 hidden rounded-full bg-orange-100 px-2 py-0.5 text-[11px] font-semibold text-orange-700 sm:inline-block dark:bg-orange-950 dark:text-orange-300">
              MCP Powered
            </span>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <ThemeToggle />
          <Link
            href="/login"
            className="rounded-xl border border-zinc-300 bg-white px-4 py-2 text-sm font-semibold text-zinc-900 shadow-sm transition hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100 dark:hover:bg-zinc-700"
          >
            Log in
          </Link>
          <Link
            href="/signup"
            className="rounded-xl bg-orange-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-orange-500"
          >
            Get started
          </Link>
        </div>
      </header>

      <main className="relative mx-auto max-w-5xl px-6 pt-12 pb-24 text-center sm:pt-16">
        <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-orange-200/80 bg-white/90 px-4 py-1.5 text-xs font-semibold text-orange-700 shadow-sm backdrop-blur dark:border-orange-900/60 dark:bg-zinc-900/90 dark:text-orange-300">
          <Sparkles className="h-3.5 w-3.5 text-orange-500" />
          Streamable HTTP MCP · LangGraph · 120 Restaurants · 3,000 Dishes
        </div>

        <h1 className="mx-auto max-w-3xl text-4xl font-extrabold tracking-tight text-zinc-900 sm:text-6xl sm:leading-[1.08] dark:text-zinc-100">
          Order food in plain English.
          <span className="mt-1 block bg-gradient-to-r from-orange-600 to-amber-500 bg-clip-text text-transparent">
            Safely, every single time.
          </span>
        </h1>

        <p className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-zinc-600 sm:text-lg dark:text-zinc-400">
          Say &ldquo;order something spicy under ₹300 arriving in 30 minutes, no peanuts, I&apos;m vegetarian&rdquo;
          and Genie filters menus across 6 cities with code-enforced diet, allergen, and confirmation guardrails.
        </p>

        <div className="mt-9 flex flex-wrap items-center justify-center gap-3.5">
          <Link
            href="/chat"
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-orange-600 to-orange-500 px-6 py-3.5 text-sm font-semibold text-white shadow-lg shadow-orange-500/25 transition hover:from-orange-700 hover:to-orange-600"
          >
            Open Genie Chat
            <ArrowRight className="h-4 w-4" />
          </Link>
          <Link
            href="/signup"
            className="rounded-xl border border-zinc-300 bg-white px-6 py-3.5 text-sm font-semibold text-zinc-800 shadow-sm transition hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100 dark:hover:bg-zinc-800"
          >
            Create Account
          </Link>
        </div>

        <div className="mx-auto mt-14 max-w-2xl rounded-2xl border border-zinc-200/90 bg-white p-5 text-left shadow-xl shadow-zinc-900/5 dark:border-zinc-800 dark:bg-zinc-900">
          <div className="flex items-center justify-between border-b border-zinc-100 pb-3 dark:border-zinc-800">
            <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400 dark:text-zinc-500">
              Live MCP Execution Preview
            </span>
            <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
              Diet: VEG · No Peanut
            </span>
          </div>
          <div className="mt-3 space-y-2 text-xs text-zinc-600 font-mono dark:text-zinc-300">
            <div className="flex items-center justify-between rounded-lg bg-zinc-50 px-3 py-2 dark:bg-zinc-950">
              <span>search_restaurants(city=&quot;Bengaluru&quot;, max_price=300, spice_level_min=4)</span>
              <span className="text-emerald-600 font-semibold dark:text-emerald-400">✓ 14ms</span>
            </div>
            <div className="flex items-center justify-between rounded-lg bg-zinc-50 px-3 py-2 dark:bg-zinc-950">
              <span>add_to_cart(dish_id=&quot;D2105&quot;, quantity=1)</span>
              <span className="text-emerald-600 font-semibold dark:text-emerald-400">✓ 8ms</span>
            </div>
            <div className="flex items-center justify-between rounded-lg bg-orange-50/80 px-3 py-2 text-orange-900 dark:bg-orange-950/50 dark:text-orange-200">
              <span>preview_order() → Waiting for explicit &ldquo;Yes&rdquo; confirmation</span>
              <CheckCircle2 className="h-4 w-4 text-orange-600 shrink-0 dark:text-orange-400" />
            </div>
          </div>
        </div>

        <div className="mt-16 grid gap-6 text-left sm:grid-cols-3">
          <div className="rounded-2xl border border-zinc-200/80 bg-white p-6 shadow-sm transition hover:shadow-md dark:border-zinc-800 dark:bg-zinc-900">
            <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-xl bg-orange-50 text-orange-600 dark:bg-orange-950/60 dark:text-orange-400">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <h3 className="text-base font-bold text-zinc-900 dark:text-zinc-100">Code-Enforced Safety</h3>
            <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
              Allergens, Veg/Jain/Eggetarian diets, closed restaurants, and ₹2,000+ approvals are enforced in Python services.
            </p>
          </div>
          <div className="rounded-2xl border border-zinc-200/80 bg-white p-6 shadow-sm transition hover:shadow-md dark:border-zinc-800 dark:bg-zinc-900">
            <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-xl bg-orange-50 text-orange-600 dark:bg-orange-950/60 dark:text-orange-400">
              <Cpu className="h-6 w-6" />
            </div>
            <h3 className="text-base font-bold text-zinc-900 dark:text-zinc-100">Remote MCP Server</h3>
            <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
              Streamable HTTP <code className="rounded bg-zinc-100 px-1.5 py-0.5 text-xs dark:bg-zinc-800">/mcp</code> endpoint with per-user Bearer auth—works with Genie, Claude, Cursor, or MCP Inspector.
            </p>
          </div>
          <div className="rounded-2xl border border-zinc-200/80 bg-white p-6 shadow-sm transition hover:shadow-md dark:border-zinc-800 dark:bg-zinc-900">
            <div className="mb-4 inline-flex h-11 w-11 items-center justify-center rounded-xl bg-orange-50 text-orange-600 dark:bg-orange-950/60 dark:text-orange-400">
              <UtensilsCrossed className="h-6 w-6" />
            </div>
            <h3 className="text-base font-bold text-zinc-900 dark:text-zinc-100">Live Cart &amp; Tracking</h3>
            <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
              Real-time tool-call trace, itemized cart preview before checkout, and simulated delivery lifecycle tracking.
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}
