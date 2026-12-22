"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  CloudSun,
  LogOut,
  MapPin,
  Menu,
  MessageSquarePlus,
  Mic,
  MicOff,
  Minus,
  Package,
  Plus,
  Send,
  Share2,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Trash2,
  User as UserIcon,
  Users,
  Volume2,
  VolumeX,
  Wrench,
  X,
  XCircle,
} from "lucide-react";
import { api, Cart, clearToken, getToken, streamChat, User } from "@/lib/api";
import { ThemeToggle } from "@/components/ThemeToggle";

const TOOL_LABELS: Record<string, string> = {
  search_restaurants: "Searching restaurants",
  get_menu: "Fetching menu",
  add_to_cart: "Adding items to cart",
  view_cart: "Viewing cart",
  update_cart_item: "Updating cart quantity",
  remove_from_cart: "Removing item from cart",
  approve_high_value_order: "Recording > ₹2,000 approval",
  preview_order: "Generating order preview",
  place_order: "Placing order",
  track_order: "Tracking order",
  cancel_order: "Cancelling order",
};

const ORDER_STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

interface ToolTraceItem {
  tool: string;
  args?: Record<string, any>;
  status: "running" | "done" | "error";
  duration_ms?: number;
}

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  tool_calls?: ToolTraceItem[];
}

function DietIndicator({ vegType, jain }: { vegType: string; jain?: boolean }) {
  const isVeg = vegType === "veg";
  const isEgg = vegType === "egg";
  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        className={`inline-flex h-3.5 w-3.5 items-center justify-center rounded-[3px] border ${
          isVeg ? "border-emerald-600" : isEgg ? "border-amber-600" : "border-rose-600"
        }`}
        title={vegType}
      >
        <span
          className={`h-1.5 w-1.5 rounded-full ${
            isVeg ? "bg-emerald-600" : isEgg ? "bg-amber-600" : "bg-rose-600"
          }`}
        />
      </span>
      {jain && (
        <span className="rounded border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-700 dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
          Jain
        </span>
      )}
    </span>
  );
}

export default function ChatPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [conversations, setConversations] = useState<
    { id: string; thread_id: string; title: string }[]
  >([]);
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [streamingText, setStreamingText] = useState("");
  const [liveTools, setLiveTools] = useState<ToolTraceItem[]>([]);
  const [pendingPreview, setPendingPreview] = useState<any | null>(null);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [listening, setListening] = useState(false);
  const [voiceOut, setVoiceOut] = useState(false);
  const [suggestions, setSuggestions] = useState<{ headline: string; picks: any[] } | null>(null);
  const [usual, setUsual] = useState<{ has_history: boolean; usual_dishes: any[] } | null>(null);
  const [trackedOrder, setTrackedOrder] = useState<any | null>(null);
  const [groupShareUrl, setGroupShareUrl] = useState<string | null>(null);
  const eventSourceRef = useRef<EventSource | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const recognitionRef = useRef<any>(null);
  const voiceOutRef = useRef<boolean>(false);
  const utteranceRef = useRef<SpeechSynthesisUtterance | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const ttsCacheRef = useRef<Map<string, string>>(new Map());
  const [speakingMsgIdx, setSpeakingMsgIdx] = useState<number | null>(null);
  const [loadingTtsIdx, setLoadingTtsIdx] = useState<number | null>(null);

  useEffect(() => {
    voiceOutRef.current = voiceOut;
    if (!voiceOut && typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }, [voiceOut]);

  useEffect(() => {
    if (!getToken()) {
      router.push("/login");
      return;
    }
    loadInitial();
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, liveTools, pendingPreview]);

  async function loadInitial() {
    try {
      const [me, activeCart, convs] = await Promise.all([
        api.me(),
        api.getCart(),
        api.listConversations(),
      ]);
      setUser(me);
      setCart(activeCart);
      setConversations(convs);
      api.getSuggestions().then(setSuggestions).catch(() => {});
      api.getUsual().then(setUsual).catch(() => {});
    } catch {
      clearToken();
      router.push("/login");
    }
  }

  function prefetchTTS(text: string) {
    const cleanText = text.replace(/[*#`_~]/g, "").trim().slice(0, 1500);
    if (!cleanText || ttsCacheRef.current.has(cleanText)) return;
    const apiBase = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";
    const tok = getToken();
    fetch(`${apiBase}/api/tts`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(tok ? { Authorization: `Bearer ${tok}` } : {}),
      },
      body: JSON.stringify({ text: cleanText }),
    })
      .then((r) => (r.ok ? r.blob() : null))
      .then((blob) => {
        if (blob) ttsCacheRef.current.set(cleanText, URL.createObjectURL(blob));
      })
      .catch(() => {});
  }

  async function speakText(text: string, force = false, msgIdx: number | null = null) {
    if (!force && !voiceOutRef.current) return;

    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current = null;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (speakingMsgIdx !== null && msgIdx === speakingMsgIdx) {
      setSpeakingMsgIdx(null);
      return;
    }

    const cleanText = text.replace(/[*#`_~]/g, "").trim().slice(0, 1500);
    if (!cleanText) return;

    const apiBase = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";
    const tok = getToken();

    try {
      const cachedUrl = ttsCacheRef.current.get(cleanText);
      let audioUrl = cachedUrl;
      if (!audioUrl) {
        if (tok) {
          // Stream directly via GET /api/tts so browser starts playback on first chunk
          audioUrl = `${apiBase}/api/tts?text=${encodeURIComponent(cleanText)}&token=${encodeURIComponent(tok)}`;
          setLoadingTtsIdx(msgIdx);
        } else {
          throw new Error("Missing token");
        }
      }

      const audio = new Audio(audioUrl);
      audioRef.current = audio;
      audio.onplaying = () => {
        setLoadingTtsIdx(null);
        setSpeakingMsgIdx(msgIdx);
      };
      audio.onended = () => {
        audioRef.current = null;
        setLoadingTtsIdx(null);
        setSpeakingMsgIdx(null);
      };
      audio.onerror = () => {
        audioRef.current = null;
        setLoadingTtsIdx(null);
        setSpeakingMsgIdx(null);
      };
      setSpeakingMsgIdx(msgIdx);
      await audio.play();
    } catch {
      setLoadingTtsIdx(null);
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        const utter = new SpeechSynthesisUtterance(cleanText);
        utteranceRef.current = utter;
        utter.onend = () => setSpeakingMsgIdx(null);
        utter.onerror = () => setSpeakingMsgIdx(null);
        window.speechSynthesis.speak(utter);
      } else {
        setSpeakingMsgIdx(null);
      }
    }
  }

  function startVoiceInput() {
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SpeechRec) {
      setError("Speech recognition (STT) is not supported in this browser. Please use Chrome or Edge.");
      return;
    }
    setError("");
    const rec = new SpeechRec();
    recognitionRef.current = rec;
    rec.lang = "en-IN";
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    setListening(true);
    let finalTranscript = "";
    rec.onresult = (event: any) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const t = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalTranscript += t + " ";
        } else {
          interim += t;
        }
      }
      setInput((finalTranscript + interim).trim());
    };
    rec.onerror = (ev: any) => {
      setListening(false);
      if (ev?.error === "not-allowed") {
        setError("Microphone access denied. Please allow mic permission in your browser.");
      } else if (ev?.error === "no-speech") {
        setError("No speech detected. Please speak clearly and try again.");
      } else if (ev?.error && ev.error !== "aborted") {
        setError(`Voice input error: ${ev.error}`);
      }
    };
    rec.onend = () => {
      setListening(false);
      recognitionRef.current = null;
      if (finalTranscript.trim()) {
        sendMessage(finalTranscript.trim());
      }
    };
    rec.start();
  }

  async function handleCreateGroupOrder() {
    setError("");
    try {
      const g = await api.createGroupOrder(cart?.restaurant_id || undefined);
      const url = `${window.location.origin}/group/${g.share_code}`;
      setGroupShareUrl(url);
      navigator.clipboard?.writeText(url).catch(() => {});
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function startNewChat() {
    setActiveThreadId(null);
    setMessages([]);
    setPendingPreview(null);
    setLiveTools([]);
    setMobileMenuOpen(false);
  }

  async function selectConversation(tid: string) {
    try {
      const conv = await api.getConversation(tid);
      setActiveThreadId(tid);
      setMessages(conv.messages || []);
      setPendingPreview(conv.pending_state?.pending_confirmation || null);
      setLiveTools([]);
      setMobileMenuOpen(false);
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function handleDeleteConversation(tid: string, e: React.MouseEvent) {
    e.stopPropagation();
    setError("");
    try {
      await api.deleteConversation(tid);
      setConversations((prev) => prev.filter((c) => c.thread_id !== tid));
      if (activeThreadId === tid) {
        setActiveThreadId(null);
        setMessages([]);
        setPendingPreview(null);
        setLiveTools([]);
      }
    } catch (err: any) {
      setError(err.message);
    }
  }

  async function sendMessage(text: string) {
    if (!text.trim() || sending) return;
    const msgText = text.trim();
    setInput("");
    setError("");
    setSending(true);
    setLiveTools([]);
    setStreamingText("");
    setMessages((prev) => [...prev, { role: "user", content: msgText }]);

    const collectedTools: ToolTraceItem[] = [];

    try {
      await streamChat(activeThreadId, msgText, (ev) => {
        if (ev.event === "thread" && ev.thread_id) {
          setActiveThreadId(ev.thread_id);
        } else if (ev.event === "tool_start") {
          const item: ToolTraceItem = { tool: ev.tool, args: ev.args, status: "running" };
          collectedTools.push(item);
          setLiveTools([...collectedTools]);
        } else if (ev.event === "tool_end") {
          let hasToolError = Boolean(ev.is_error);
          try {
            const parsedOut = JSON.parse(ev.output || "{}");
            if (parsedOut && typeof parsedOut === "object" && "error" in parsedOut) {
              hasToolError = true;
            }
          } catch {
            // ignore non-JSON tool output
          }
          const idx = collectedTools.findLastIndex((t) => t.tool === ev.tool && t.status === "running");
          if (idx >= 0) {
            collectedTools[idx] = {
              ...collectedTools[idx],
              status: hasToolError ? "error" : "done",
              duration_ms: ev.duration_ms,
            };
          } else {
            collectedTools.push({
              tool: ev.tool,
              args: ev.args,
              status: hasToolError ? "error" : "done",
              duration_ms: ev.duration_ms,
            });
          }
          setLiveTools([...collectedTools]);
        } else if (ev.event === "cart_updated" && ev.cart) {
          setCart(ev.cart);
        } else if (ev.event === "approval_requested" && ev.preview) {
          setPendingPreview(ev.preview);
        } else if (ev.event === "order_placed") {
          setPendingPreview(null);
          api.getCart().then(setCart).catch(() => {});
          if (ev.order?.id) {
            setTrackedOrder(ev.order);
            eventSourceRef.current?.close();
            const tok = getToken();
            const apiBase = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";
            if (tok) {
              const es = new EventSource(`${apiBase}/api/orders/${ev.order.id}/stream?token=${encodeURIComponent(tok)}`);
              es.onmessage = (msg) => {
                try {
                  const data = JSON.parse(msg.data);
                  setTrackedOrder(data);
                  if (data.status === "DELIVERED" || data.status === "CANCELLED") {
                    es.close();
                  }
                } catch {
                  // ignore parse errors
                }
              };
              eventSourceRef.current = es;
            }
          }
        } else if (ev.event === "token" && ev.delta) {
          setStreamingText((prev) => prev + ev.delta);
        } else if (ev.event === "message") {
          setMessages((prev) => [
            ...prev,
            { role: "assistant", content: ev.reply, tool_calls: [...collectedTools] },
          ]);
          setStreamingText("");
          prefetchTTS(ev.reply);
          speakText(ev.reply);
          if (ev.cart) setCart(ev.cart);
          setPendingPreview(ev.pending_confirmation || null);
          setLiveTools([]);
          api.listConversations().then(setConversations).catch(() => {});
        } else if (ev.event === "error") {
          setError(ev.detail || "Agent error");
        }
      });
    } catch (err: any) {
      setError(err.message || "Failed to send message");
    } finally {
      setSending(false);
    }
  }

  async function handleQtyChange(itemId: string, newQty: number) {
    try {
      const updated = await api.updateCartItem(itemId, newQty);
      setCart(updated);
      setPendingPreview(null);
    } catch (err: any) {
      setError(err.message);
    }
  }

  function handleLogout() {
    clearToken();
    router.push("/login");
  }

  const totalCartItems = cart ? cart.items.reduce((acc, i) => acc + i.quantity, 0) : 0;

  const sidebarContent = (
    <div className="flex h-full flex-col bg-zinc-950 text-zinc-100 dark:border-r dark:border-zinc-800">
      <div className="flex items-center justify-between border-b border-zinc-800/80 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-orange-500 to-orange-600 text-xs font-extrabold text-white shadow-md shadow-orange-500/20">
            TG
          </div>
          <span className="font-bold tracking-tight text-white">Twiggy Genie</span>
        </div>
        <button
          onClick={() => setMobileMenuOpen(false)}
          className="rounded-lg p-1 text-zinc-400 hover:bg-zinc-800 md:hidden"
          aria-label="Close navigation menu"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="p-3">
        <button
          onClick={startNewChat}
          className="flex w-full items-center justify-center gap-2 rounded-xl bg-orange-600 px-3 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-orange-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-400"
        >
          <MessageSquarePlus className="h-4 w-4" />
          New Order Chat
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 space-y-1">
        <div className="px-2 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
          Recent Chats
        </div>
        {conversations.length === 0 ? (
          <p className="px-2 py-2 text-xs text-zinc-500">No conversations yet.</p>
        ) : (
          conversations.map((c) => (
            <div
              key={c.thread_id}
              className={`group flex items-center gap-1 rounded-xl px-2 py-1 transition ${
                activeThreadId === c.thread_id
                  ? "bg-zinc-800 text-white"
                  : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
              }`}
            >
              <button
                onClick={() => selectConversation(c.thread_id)}
                className="flex-1 truncate px-1.5 py-1 text-left text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 rounded"
              >
                {c.title}
              </button>
              <button
                type="button"
                onClick={(e) => handleDeleteConversation(c.thread_id, e)}
                aria-label={`Delete chat ${c.title}`}
                title="Delete chat"
                className="rounded-lg p-1 text-zinc-500 opacity-70 transition hover:bg-rose-950/70 hover:text-rose-400 group-hover:opacity-100 focus-visible:opacity-100"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))
        )}
      </div>

      <div className="border-t border-zinc-800/80 p-3 space-y-1">
        <Link
          href="/orders"
          className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-zinc-300 transition hover:bg-zinc-900 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500"
        >
          <Package className="h-4 w-4 text-zinc-400" />
          Order History
        </Link>
        <Link
          href="/profile"
          className="flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-zinc-300 transition hover:bg-zinc-900 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500"
        >
          <UserIcon className="h-4 w-4 text-zinc-400" />
          <span className="truncate">Profile ({user?.diet})</span>
        </Link>
        <button
          onClick={handleLogout}
          className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-rose-400 transition hover:bg-rose-950/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500"
        >
          <LogOut className="h-4 w-4" />
          Logout
        </button>
      </div>
    </div>
  );

  const cartPanelContent = (
    <div className="flex h-full flex-col bg-white dark:bg-zinc-900">
      <div className="flex items-center justify-between border-b border-zinc-200/80 px-5 py-4 dark:border-zinc-800">
        <div className="flex items-center gap-2 font-bold text-zinc-900 dark:text-zinc-100">
          <ShoppingBag className="h-4 w-4 text-orange-600" />
          Live Cart
        </div>
        <div className="flex items-center gap-2">
          {totalCartItems > 0 && (
            <span className="rounded-full bg-orange-100 px-2.5 py-0.5 text-xs font-semibold text-orange-700 tabular-nums dark:bg-orange-950 dark:text-orange-300">
              {totalCartItems} {totalCartItems === 1 ? "item" : "items"}
            </span>
          )}
          <button
            onClick={() => setMobileCartOpen(false)}
            className="rounded-lg p-1 text-zinc-500 hover:bg-zinc-100 lg:hidden dark:text-zinc-400 dark:hover:bg-zinc-800"
            aria-label="Close cart"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        {!cart || cart.items.length === 0 ? (
          <div className="mt-16 flex flex-col items-center px-4 text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-zinc-100 text-zinc-400 dark:bg-zinc-800 dark:text-zinc-500">
              <ShoppingBag className="h-6 w-6" />
            </div>
            <p className="text-sm font-medium text-zinc-700 dark:text-zinc-300">Your cart is empty</p>
            <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
              Ask Genie to find dishes and they will appear here live.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="rounded-xl border border-zinc-200/80 bg-[#FAF9F6] p-3.5 dark:border-zinc-800 dark:bg-zinc-950">
              <div className="text-sm font-bold text-zinc-900 dark:text-zinc-100">{cart.restaurant_name}</div>
              {cart.estimated_delivery_minutes && (
                <div className="mt-1 inline-flex items-center gap-1.5 text-xs font-medium text-zinc-600 tabular-nums dark:text-zinc-400">
                  <Clock className="h-3.5 w-3.5 text-orange-600" />
                  Est. delivery in {cart.estimated_delivery_minutes} mins
                </div>
              )}
            </div>

            <div className="space-y-2.5">
              {cart.items.map((item) => (
                <div
                  key={item.id}
                  className="rounded-xl border border-zinc-200/80 bg-white p-3.5 shadow-sm dark:border-zinc-800 dark:bg-zinc-950"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0 space-y-1">
                      <DietIndicator vegType={item.veg_type} jain={item.jain_friendly} />
                      <div className="text-sm font-semibold leading-snug text-zinc-900 break-words dark:text-zinc-100">
                        {item.dish_name}
                      </div>
                      <div className="text-xs text-zinc-500 tabular-nums dark:text-zinc-400">
                        ₹{item.unit_price} each
                      </div>
                    </div>
                    <button
                      onClick={() => handleQtyChange(item.id, 0)}
                      className="rounded-lg p-1 text-zinc-400 transition hover:bg-rose-50 hover:text-rose-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 dark:hover:bg-rose-950/50"
                      aria-label={`Remove ${item.dish_name}`}
                      title="Remove"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                  <div className="mt-3 flex items-center justify-between">
                    <div className="flex items-center gap-2.5 rounded-lg border border-zinc-200 bg-zinc-50 px-2 py-1 dark:border-zinc-700 dark:bg-zinc-900">
                      <button
                        onClick={() => handleQtyChange(item.id, item.quantity - 1)}
                        className="rounded p-0.5 text-zinc-600 hover:text-orange-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 dark:text-zinc-300"
                        aria-label={`Decrease quantity of ${item.dish_name}`}
                      >
                        <Minus className="h-3.5 w-3.5" />
                      </button>
                      <span className="min-w-[1.25rem] text-center text-xs font-bold tabular-nums">
                        {item.quantity}
                      </span>
                      <button
                        onClick={() => handleQtyChange(item.id, item.quantity + 1)}
                        className="rounded p-0.5 text-zinc-600 hover:text-orange-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 dark:text-zinc-300"
                        aria-label={`Increase quantity of ${item.dish_name}`}
                      >
                        <Plus className="h-3.5 w-3.5" />
                      </button>
                    </div>
                    <span className="text-sm font-bold text-zinc-900 tabular-nums dark:text-zinc-100">
                      ₹{item.subtotal}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {cart && cart.items.length > 0 && (
        <div className="border-t border-zinc-200 bg-[#FAF9F6] p-4 space-y-3 dark:border-zinc-800 dark:bg-zinc-950">
          <div className="flex items-center justify-between">
            <span className="text-sm font-medium text-zinc-600 dark:text-zinc-400">Item Total</span>
            <span className="text-lg font-extrabold text-zinc-900 tabular-nums dark:text-zinc-100">
              ₹{cart.total}
            </span>
          </div>
          {cart.requires_high_value_approval && (
            <div className="rounded-xl border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 space-y-2 dark:border-amber-700 dark:bg-amber-950/60 dark:text-amber-200">
              <div className="flex items-center gap-1.5 font-bold">
                <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 dark:text-amber-400" />
                High-value order (&gt; ₹2,000)
              </div>
              <p>Requires explicit extra approval before checkout.</p>
              <button
                onClick={() => sendMessage("Yes, I explicitly approve this high-value order over ₹2,000.")}
                disabled={sending}
                className="w-full rounded-lg bg-amber-600 px-3 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-amber-700 disabled:opacity-50"
              >
                Approve &gt; ₹2,000 Order
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-[#FAF9F6] text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100">
      {/* Desktop Left Sidebar */}
      <aside className="hidden w-64 shrink-0 md:block">{sidebarContent}</aside>

      {/* Mobile Left Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 flex md:hidden">
          <div className="fixed inset-0 bg-black/50 backdrop-blur-xs" onClick={() => setMobileMenuOpen(false)} />
          <div className="relative z-50 h-full w-64 max-w-[80vw] shadow-2xl">{sidebarContent}</div>
        </div>
      )}

      {/* Main Chat Panel */}
      <main className="flex flex-1 flex-col min-w-0">
        <header className="flex items-center justify-between border-b border-zinc-200/80 bg-white/90 px-4 py-3.5 backdrop-blur sm:px-6 dark:border-zinc-800 dark:bg-zinc-900/90">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileMenuOpen(true)}
              className="rounded-xl p-1.5 text-zinc-600 hover:bg-zinc-100 md:hidden dark:text-zinc-300 dark:hover:bg-zinc-800"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-bold tracking-tight text-zinc-900 truncate dark:text-zinc-100">
                  Genie Assistant
                </h1>
                <span className="hidden items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 sm:inline-flex dark:bg-emerald-950/70 dark:text-emerald-300">
                  <ShieldCheck className="h-3.5 w-3.5" /> Guardrails Active
                </span>
              </div>
              {user && (
                <p className="mt-0.5 text-xs sm:text-sm text-zinc-500 truncate dark:text-zinc-400">
                  {user.city} · <span className="font-semibold uppercase text-zinc-700 dark:text-zinc-200">{user.diet}</span>
                  {user.allergens.length > 0 && ` · Blocking: ${user.allergens.join(", ")}`}
                </p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCreateGroupOrder}
              title="Start a Group Order with friends"
              className="hidden sm:inline-flex items-center gap-1.5 rounded-xl border border-zinc-200 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-700 shadow-sm hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200 dark:hover:bg-zinc-700"
            >
              <Users className="h-4 w-4 text-orange-600" />
              <span>Group Order</span>
            </button>
            <button
              type="button"
              onClick={() => setVoiceOut((v) => !v)}
              title={voiceOut ? "Mute Genie voice replies" : "Speak Genie replies aloud"}
              aria-label={voiceOut ? "Mute Genie voice replies" : "Speak Genie replies aloud"}
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold shadow-sm transition ${
                voiceOut
                  ? "border-orange-400 bg-orange-50 text-orange-700 dark:border-orange-600 dark:bg-orange-950/60 dark:text-orange-300"
                  : "border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200"
              }`}
            >
              {voiceOut ? <Volume2 className="h-4 w-4" /> : <VolumeX className="h-4 w-4" />}
              <span className="hidden sm:inline">{voiceOut ? "Voice On" : "Voice"}</span>
            </button>
            <ThemeToggle />
            <button
              onClick={() => setMobileCartOpen(true)}
              className="flex items-center gap-1.5 rounded-xl border border-zinc-200 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-800 shadow-sm hover:bg-zinc-50 lg:hidden dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200"
              aria-label="Open cart"
            >
              <ShoppingBag className="h-4 w-4 text-orange-600" />
              <span className="tabular-nums">Cart ({totalCartItems})</span>
            </button>
          </div>
        </header>

        <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-5">
          {groupShareUrl && (
            <div className="mx-auto flex max-w-2xl flex-wrap items-center justify-between gap-2 rounded-xl border border-orange-200 bg-orange-50 px-4 py-3 text-xs dark:border-orange-800 dark:bg-orange-950/50">
              <div className="flex items-center gap-2 text-orange-900 dark:text-orange-200">
                <Share2 className="h-4 w-4 text-orange-600 shrink-0" />
                <span>
                  Group Order Link copied! Share with friends:{" "}
                  <Link href={groupShareUrl.replace(window.location.origin, "")} className="font-mono font-bold underline">
                    {groupShareUrl}
                  </Link>
                </span>
              </div>
              <button onClick={() => setGroupShareUrl(null)} className="text-orange-700 hover:underline dark:text-orange-300">
                Dismiss
              </button>
            </div>
          )}

          {messages.length === 0 && (
            <div className="mx-auto mt-8 max-w-xl text-center">
              <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-orange-500 to-amber-500 text-white shadow-lg shadow-orange-500/25">
                <Sparkles className="h-7 w-7" />
              </div>
              <h2 className="text-2xl font-extrabold tracking-tight text-zinc-900 dark:text-zinc-100">
                What are you craving today?
              </h2>
              <p className="mt-2 text-base text-zinc-600 dark:text-zinc-400">
                Order by typing, speaking (mic), or in Hinglish. Every dish is checked against your profile.
              </p>

              {usual?.has_history && usual.usual_dishes?.length > 0 && (
                <div className="mt-4 rounded-2xl border border-orange-200 bg-orange-50/70 p-3.5 text-left dark:border-orange-900/60 dark:bg-orange-950/30">
                  <div className="text-xs font-bold text-orange-700 dark:text-orange-300">
                    Your Usual (from past orders)
                  </div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {usual.usual_dishes.slice(0, 2).map((d: any) => (
                      <button
                        key={d.dish_id}
                        onClick={() => sendMessage(`Order my usual: ${d.dish_name} from ${d.restaurant_name}`)}
                        className="rounded-xl border border-orange-200 bg-white px-3 py-1.5 text-xs font-semibold text-zinc-800 shadow-sm hover:bg-orange-100/60 dark:border-orange-800 dark:bg-zinc-900 dark:text-zinc-100"
                      >
                        {d.dish_name} · {d.restaurant_name} ({d.count}×)
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {suggestions && suggestions.picks?.length > 0 && (
                <div className="mt-6 rounded-2xl border border-zinc-200/90 bg-white p-4 text-left shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
                  <div className="mb-2.5 flex items-center gap-2 text-xs font-bold text-orange-600 dark:text-orange-400">
                    <CloudSun className="h-4 w-4" />
                    {suggestions.headline}
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {suggestions.picks.map((p: any) => (
                      <button
                        key={p.dish_id}
                        onClick={() => sendMessage(p.prompt)}
                        className="rounded-xl border border-zinc-200/80 bg-[#FAF9F6] p-2.5 text-left text-xs transition hover:border-orange-300 hover:bg-orange-50/50 dark:border-zinc-800 dark:bg-zinc-950 dark:hover:border-orange-600"
                      >
                        <div className="font-bold text-zinc-900 truncate dark:text-zinc-100">{p.dish_name}</div>
                        <div className="text-zinc-500 truncate dark:text-zinc-400">
                          {p.restaurant_name} · ₹{p.price} · {p.eta_minutes}m
                        </div>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="mt-5 grid gap-3 sm:grid-cols-2 text-left">
                {[
                  "Order something spicy under ₹300 arriving in 30 mins",
                  "Bhai kuch teekha veg order kar do ₹300 ke andar",
                  "Show me top rated restaurants in my city",
                  "Get me a light lunch under ₹250",
                ].map((prompt) => (
                  <button
                    key={prompt}
                    onClick={() => sendMessage(prompt)}
                    className="rounded-xl border border-zinc-200/90 bg-white p-4 text-sm font-medium text-zinc-700 shadow-sm transition hover:border-orange-300 hover:bg-orange-50/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200 dark:hover:border-orange-500/60 dark:hover:bg-zinc-800"
                  >
                    &ldquo;{prompt}&rdquo;
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m, idx) => (
            <div key={idx} className={`flex flex-col ${m.role === "user" ? "items-end" : "items-start"}`}>
              {m.tool_calls && m.tool_calls.length > 0 && (
                <div className="mb-2 max-w-2xl rounded-xl border border-zinc-200/80 bg-white px-4 py-3 text-xs sm:text-sm text-zinc-600 shadow-sm space-y-1.5 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400 dark:text-zinc-500">
                    MCP Tool Trace
                  </div>
                  {m.tool_calls.map((tc, i) => (
                    <div key={i} className="flex items-center gap-2">
                      <Wrench className="h-3.5 w-3.5 text-zinc-400 shrink-0" />
                      <span className="font-medium text-zinc-800 dark:text-zinc-200">
                        {TOOL_LABELS[tc.tool] || tc.tool}
                      </span>
                      <span className="font-mono text-[11px] text-zinc-400">({tc.tool})</span>
                      {tc.status === "error" ? (
                        <span className="font-semibold text-rose-600 dark:text-rose-400">
                          ✕ Error {tc.duration_ms ? `(${tc.duration_ms}ms)` : ""}
                        </span>
                      ) : (
                        <span className="font-medium text-emerald-600 tabular-nums dark:text-emerald-400">
                          ✓ {tc.duration_ms ? `${tc.duration_ms}ms` : ""}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              )}
              <div
                className={`max-w-2xl rounded-2xl px-5 py-3.5 text-base leading-relaxed whitespace-pre-wrap break-words ${
                  m.role === "user"
                    ? "bg-gradient-to-r from-orange-600 to-orange-500 text-white shadow-md shadow-orange-500/20"
                    : "border border-zinc-200/90 bg-white text-zinc-800 shadow-sm dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100"
                }`}
              >
                {m.content}
                {m.role === "assistant" && (
                  <div className="mt-2 flex justify-end">
                    <button
                      type="button"
                      onClick={() => speakText(m.content, true, idx)}
                      aria-label={speakingMsgIdx === idx ? "Stop speaking" : "Read reply aloud"}
                      title={speakingMsgIdx === idx ? "Stop speaking" : "Read reply aloud (TTS)"}
                      className={`inline-flex items-center gap-1 rounded-lg px-2 py-0.5 text-[11px] font-medium transition ${
                        speakingMsgIdx === idx
                          ? "bg-orange-100 text-orange-700 dark:bg-orange-950 dark:text-orange-300"
                          : "text-zinc-400 hover:bg-zinc-100 hover:text-zinc-700 dark:hover:bg-zinc-800 dark:hover:text-zinc-200"
                      }`}
                    >
                      <Volume2 className="h-3 w-3" />
                      {loadingTtsIdx === idx ? "Loading..." : speakingMsgIdx === idx ? "Stop" : "Speak"}
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}

          {sending && (
            <div className="flex flex-col items-start space-y-2">
              {liveTools.length > 0 && (
                <div className="max-w-2xl rounded-xl border border-orange-200 bg-orange-50/80 px-4 py-3 text-xs sm:text-sm text-zinc-700 space-y-1.5 dark:border-orange-900/60 dark:bg-orange-950/40 dark:text-zinc-200">
                  {liveTools.map((tc, i) => (
                    <div key={i} className="flex items-center gap-2">
                      <Wrench className="h-3.5 w-3.5 text-orange-500 shrink-0" />
                      <span className="font-mono font-medium">{tc.tool}</span>
                      {tc.status === "running" ? (
                        <span className="font-medium text-orange-600 animate-pulse dark:text-orange-400">
                          running...
                        </span>
                      ) : tc.status === "error" ? (
                        <span className="font-semibold text-rose-600 dark:text-rose-400">
                          ✕ Error ({tc.duration_ms}ms)
                        </span>
                      ) : (
                        <span className="font-medium text-emerald-600 tabular-nums dark:text-emerald-400">
                          ✓ {tc.duration_ms}ms
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              )}
              <div className="max-w-2xl rounded-2xl border border-zinc-200 bg-white px-5 py-3.5 text-base leading-relaxed text-zinc-800 shadow-sm whitespace-pre-wrap break-words dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-100">
                {streamingText ? (
                  <>
                    {streamingText}
                    <span className="ml-1 inline-block h-4 w-1.5 animate-pulse bg-orange-500 align-middle" />
                  </>
                ) : (
                  <span className="text-zinc-500 dark:text-zinc-400">Genie is thinking...</span>
                )}
              </div>
            </div>
          )}

          {pendingPreview && (
            <div className="max-w-2xl rounded-2xl border border-orange-200 bg-white p-5 shadow-lg shadow-orange-500/5 space-y-3.5 dark:border-orange-900/60 dark:bg-zinc-900">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-base font-bold text-zinc-900 dark:text-zinc-100">
                  <CheckCircle2 className="h-5 w-5 text-orange-600 shrink-0" />
                  Order Preview — Ready to Confirm
                </div>
                <span className="rounded-full bg-orange-100 px-3 py-0.5 text-xs font-semibold text-orange-700 tabular-nums dark:bg-orange-950 dark:text-orange-300">
                  ETA {pendingPreview.estimated_delivery_minutes} mins
                </span>
              </div>

              <div className="rounded-xl border border-zinc-200/80 bg-[#FAF9F6] p-4 text-sm text-zinc-800 space-y-2 dark:border-zinc-800 dark:bg-zinc-950 dark:text-zinc-200">
                <div className="font-bold text-base text-zinc-900 dark:text-zinc-100">
                  {pendingPreview.restaurant_name}
                </div>
                {Array.isArray(pendingPreview.items) &&
                  pendingPreview.items.map((it: any, i: number) => (
                    <div key={i} className="flex justify-between text-zinc-700 dark:text-zinc-300">
                      <span>
                        {it.quantity}× {it.dish_name}
                      </span>
                      <span className="font-semibold tabular-nums">₹{it.subtotal}</span>
                    </div>
                  ))}
                <div className="border-t border-zinc-200 pt-2 flex justify-between text-base font-bold text-zinc-900 dark:border-zinc-800 dark:text-zinc-100">
                  <span>Total</span>
                  <span className="tabular-nums">₹{pendingPreview.total}</span>
                </div>
                {pendingPreview.delivery_address && (
                  <div className="flex items-center gap-1.5 pt-1 text-xs text-zinc-600 dark:text-zinc-400">
                    <MapPin className="h-3.5 w-3.5 text-orange-600 shrink-0" />
                    <span>{pendingPreview.delivery_address}</span>
                  </div>
                )}
              </div>

              <div className="flex flex-wrap gap-2.5">
                <button
                  onClick={() => sendMessage("Yes, confirm and place the order.")}
                  disabled={sending}
                  className="rounded-xl bg-gradient-to-r from-orange-600 to-orange-500 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:from-orange-700 hover:to-orange-600 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500"
                >
                  Confirm Order
                </button>
                <button
                  onClick={() => {
                    setInput("Change my order: ");
                    inputRef.current?.focus();
                  }}
                  disabled={sending}
                  className="rounded-xl border border-zinc-300 bg-white px-4 py-2.5 text-sm font-semibold text-zinc-800 transition hover:bg-zinc-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200 dark:hover:bg-zinc-700"
                >
                  Change Order
                </button>
                <button
                  onClick={() => {
                    setPendingPreview(null);
                    sendMessage("No, do not place the order.");
                  }}
                  disabled={sending}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-200 bg-zinc-50 px-4 py-2.5 text-sm font-medium text-zinc-600 transition hover:bg-zinc-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-zinc-400 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300 dark:hover:bg-zinc-700"
                >
                  <XCircle className="h-4 w-4" />
                  Decline
                </button>
              </div>
            </div>
          )}

          {trackedOrder && (
            <div className="max-w-2xl rounded-2xl border border-emerald-200 bg-white p-5 shadow-md space-y-3 dark:border-emerald-900/60 dark:bg-zinc-900">
              <div className="flex items-center justify-between">
                <div>
                  <span className="font-mono text-xs text-zinc-400">{trackedOrder.id}</span>
                  <div className="font-bold text-base text-zinc-900 dark:text-zinc-100">
                    Live Tracking · {trackedOrder.restaurant_name || trackedOrder.restaurant_id}
                  </div>
                </div>
                <span className="rounded-full bg-orange-100 px-3 py-1 text-xs font-bold text-orange-700 dark:bg-orange-950 dark:text-orange-300">
                  {trackedOrder.status.replace(/_/g, " ")}
                </span>
              </div>
              {trackedOrder.status !== "CANCELLED" && (
                <div className="grid grid-cols-5 gap-1.5">
                  {ORDER_STEPS.map((st, idx) => {
                    const curIdx = ORDER_STEPS.indexOf(trackedOrder.status);
                    return (
                      <div key={st} className="text-center">
                        <div
                          className={`h-2 rounded-full ${
                            idx < curIdx
                              ? "bg-emerald-500"
                              : idx === curIdx
                              ? "bg-orange-600 animate-pulse"
                              : "bg-zinc-200 dark:bg-zinc-700"
                          }`}
                        />
                        <span className="mt-1 block text-[10px] font-semibold text-zinc-500 dark:text-zinc-400">
                          {st.replace(/_/g, " ")}
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {error && (
            <div className="max-w-2xl rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm font-medium text-rose-700 dark:border-rose-900 dark:bg-rose-950/60 dark:text-rose-300">
              {error}
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Highlighted Chat Search / Composer Bar */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendMessage(input);
          }}
          className="border-t border-zinc-200/80 bg-white/95 px-4 py-4 backdrop-blur dark:border-zinc-800 dark:bg-zinc-900/95"
        >
          <div className="mx-auto flex max-w-3xl items-center gap-2.5 rounded-2xl border-2 border-orange-400/70 bg-white p-1.5 pl-4 shadow-lg shadow-orange-500/10 ring-1 ring-orange-500/10 transition focus-within:border-orange-500 focus-within:ring-4 focus-within:ring-orange-500/20 dark:border-orange-500/50 dark:bg-zinc-950">
            <input
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder={listening ? "Listening... speak your order now" : "Ask Genie in English or Hinglish (e.g. 'spicy veg under ₹300')..."}
              className="flex-1 min-w-0 bg-transparent py-2.5 text-base font-medium text-zinc-900 placeholder:text-zinc-400 focus:outline-none dark:text-zinc-100 dark:placeholder:text-zinc-500"
            />
            <button
              type="button"
              onClick={startVoiceInput}
              disabled={sending}
              aria-label="Voice order microphone"
              title="Speak your order"
              className={`rounded-xl p-2.5 transition ${
                listening
                  ? "bg-rose-600 text-white animate-pulse"
                  : "bg-zinc-100 text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-200 dark:hover:bg-zinc-700"
              }`}
            >
              {listening ? <MicOff className="h-5 w-5" /> : <Mic className="h-5 w-5" />}
            </button>
            <button
              type="submit"
              disabled={sending || !input.trim()}
              aria-label="Send message"
              className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-orange-600 to-orange-500 px-6 py-3 text-sm font-bold text-white shadow-md shadow-orange-500/30 transition hover:from-orange-700 hover:to-orange-600 active:scale-[0.98] disabled:opacity-75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-orange-500"
            >
              <Send className="h-4 w-4" />
              <span>Send</span>
            </button>
          </div>
        </form>
      </main>

      {/* Desktop Right Live Cart Panel */}
      <aside className="hidden w-80 shrink-0 border-l border-zinc-200/80 lg:block dark:border-zinc-800">
        {cartPanelContent}
      </aside>

      {/* Mobile Cart Drawer */}
      {mobileCartOpen && (
        <div className="fixed inset-0 z-40 flex justify-end lg:hidden">
          <div className="fixed inset-0 bg-black/50 backdrop-blur-xs" onClick={() => setMobileCartOpen(false)} />
          <div className="relative z-50 h-full w-80 max-w-[85vw] shadow-2xl">{cartPanelContent}</div>
        </div>
      )}
    </div>
  );
}
