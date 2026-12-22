"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { ArrowLeft, Plus, RefreshCw, ShoppingBag, Users } from "lucide-react";
import { api, getToken, publicGroupFetch } from "@/lib/api";
import { ThemeToggle } from "@/components/ThemeToggle";

export default function GroupOrderPage() {
  const params = useParams<{ code: string }>();
  const router = useRouter();
  const code = params.code;

  const [group, setGroup] = useState<any>(null);
  const [menu, setMenu] = useState<any[]>([]);
  const [friendName, setFriendName] = useState("");
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [hasToken, setHasToken] = useState(false);

  async function loadGroup() {
    try {
      const [g, m] = await Promise.all([
        publicGroupFetch<any>(`/api/group-orders/${code}`),
        publicGroupFetch<any>(`/api/group-orders/${code}/menu`),
      ]);
      setGroup(g);
      setMenu(m.dishes || []);
    } catch (err: any) {
      setError(err.message || "Failed to load group order");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    setHasToken(Boolean(getToken()));
    loadGroup();
    const id = setInterval(loadGroup, 6000);
    return () => clearInterval(id);
  }, [code]);

  async function handleAddDish(dishId: string) {
    if (!friendName.trim()) {
      setError("Please enter your name first so friends know who added what!");
      return;
    }
    setError("");
    try {
      const updated = await publicGroupFetch<any>(`/api/group-orders/${code}/items`, {
        method: "POST",
        body: JSON.stringify({
          participant_name: friendName.trim(),
          dish_id: dishId,
          quantity: 1,
        }),
      });
      setGroup(updated);
      setNotice(`Added dish under ${friendName.trim()}!`);
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleSyncToHostCart() {
    setSyncing(true);
    setError("");
    try {
      const res = await api.syncGroupOrderToCart(code);
      if (res.skipped_unsafe_items.length > 0) {
        alert(`Loaded safe items! Skipped due to your profile guardrails:\n${res.skipped_unsafe_items.join("\n")}`);
      }
      router.push("/chat");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setSyncing(false);
    }
  }

  if (loading) {
    return <div className="min-h-screen bg-[#FAF9F6] p-8 text-sm text-zinc-500 dark:bg-zinc-950">Loading group order...</div>;
  }

  return (
    <div className="min-h-screen bg-[#FAF9F6] px-4 py-8 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100">
      <div className="mx-auto max-w-5xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href="/chat"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Genie Chat
          </Link>
          <div className="flex items-center gap-2">
            <ThemeToggle />
            <button
              onClick={loadGroup}
              className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-300 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </div>

        {group && (
          <div className="rounded-2xl border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="inline-flex items-center gap-2 rounded-full bg-orange-100 px-3 py-1 text-xs font-bold text-orange-700 dark:bg-orange-950 dark:text-orange-300">
                  <Users className="h-3.5 w-3.5" />
                  Group Order · {group.share_code}
                </div>
                <h1 className="mt-2 text-2xl font-extrabold text-zinc-900 dark:text-zinc-100">
                  {group.restaurant_name}
                </h1>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                <input
                  value={friendName}
                  onChange={(e) => setFriendName(e.target.value)}
                  placeholder="Your name (e.g. Rohan)"
                  className="rounded-xl border border-zinc-300 bg-[#FAF9F6] px-3.5 py-2 text-sm text-zinc-900 focus:border-orange-500 focus:outline-none dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100"
                />
                {hasToken && group.items?.length > 0 && (
                  <button
                    onClick={handleSyncToHostCart}
                    disabled={syncing}
                    className="rounded-xl bg-gradient-to-r from-orange-600 to-orange-500 px-4 py-2 text-sm font-semibold text-white shadow-md hover:from-orange-700 hover:to-orange-600 disabled:opacity-50"
                  >
                    {syncing ? "Loading..." : "Load Group Items into My Cart"}
                  </button>
                )}
              </div>
            </div>
          </div>
        )}

        {error && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700 dark:border-rose-900 dark:bg-rose-950/60 dark:text-rose-300">
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/60 dark:text-emerald-300">
            {notice}
          </div>
        )}

        <div className="grid gap-6 lg:grid-cols-3">
          {/* Menu */}
          <div className="lg:col-span-2 space-y-3">
            <h2 className="text-lg font-bold">Restaurant Menu</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              {menu.map((d) => (
                <div
                  key={d.id}
                  className="flex items-center justify-between rounded-xl border border-zinc-200 bg-white p-4 shadow-sm dark:border-zinc-800 dark:bg-zinc-900"
                >
                  <div className="min-w-0 pr-2">
                    <div className="font-semibold text-sm text-zinc-900 truncate dark:text-zinc-100">{d.name}</div>
                    <div className="text-xs text-zinc-500 dark:text-zinc-400">
                      ₹{d.price} · {d.veg_type} {d.jain_friendly ? "· Jain" : ""}
                    </div>
                  </div>
                  <button
                    onClick={() => handleAddDish(d.id)}
                    className="inline-flex items-center gap-1 rounded-lg bg-orange-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-orange-500 shrink-0"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    Add
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* Shared Group Cart */}
          <div className="rounded-2xl border border-zinc-200 bg-white p-5 shadow-sm h-fit dark:border-zinc-800 dark:bg-zinc-900">
            <div className="flex items-center gap-2 font-bold text-base border-b border-zinc-100 pb-3 dark:border-zinc-800">
              <ShoppingBag className="h-4 w-4 text-orange-600" />
              Shared Group Cart
            </div>
            {!group?.items?.length ? (
              <p className="mt-4 text-xs text-zinc-500">No items added yet. Enter your name and add a dish!</p>
            ) : (
              <div className="mt-4 space-y-3">
                {group.items.map((it: any) => (
                  <div key={it.id} className="flex justify-between text-sm">
                    <div>
                      <div className="font-medium">{it.quantity}× {it.dish_name}</div>
                      <div className="text-xs text-orange-600 font-semibold">Added by {it.participant_name}</div>
                    </div>
                    <span className="font-bold tabular-nums">₹{it.subtotal}</span>
                  </div>
                ))}
                <div className="border-t border-zinc-100 pt-3 flex justify-between font-extrabold dark:border-zinc-800">
                  <span>Group Total</span>
                  <span className="tabular-nums">₹{group.total}</span>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
