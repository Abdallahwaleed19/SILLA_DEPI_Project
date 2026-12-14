import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import { Sparkles, ChefHat, Send, Check, Eye, Plus, Clock, ShoppingBag, History, MessageSquarePlus, Trash2 } from "lucide-react";
import { useSilla } from "../context";
import api from "../services/api";
import RecipeCover from "../components/RecipeCover";

const STORAGE_KEY = "silla_cook_sessions_v1";

const QUICK_PROMPTS = {
  ar: [
    "عايز أعمل مكرونة بشاميل لـ 4 أفراد بميزانية 300 جنيه",
    "كشري مصري لـ 6 أفراد",
    "ملوخية بالفراخ سريعة في 45 دقيقة",
    "طاجن بامية باللحمة لـ 4 أشخاص",
  ],
  en: [
    "Macaroni béchamel for 4 people under 300 EGP",
    "Egyptian Koshari for 6 people",
    "Quick Molokhia with chicken in 45 mins",
    "Okra tagine with lamb for 4",
  ],
};

function makeWelcomeMsg(lang) {
  return {
    sender: "bot",
    text:
      lang === "ar"
        ? "أهلاً بك في مساعد سيلا الذكي (RAG)! 👩‍🍳\nاسألني عن أي أكلة بالعامية أو الإنجليزية، وهحسب لك المقادير، وقت التحضير، النواقص من مطبخك، وأرخص تكلفة في السوبرماركت!"
        : "Welcome to SILLA RAG Chef Assistant! 👩‍🍳\nAsk me for any dish with servings, budget, or time limit — I'll retrieve exact recipes, check your pantry, and estimate store costs!",
    recipes: [],
    entities: {},
  };
}

export default function Cook() {
  const {
    query,
    setQuery,
    addRecipe,
    setServ,
    plan,
    pantry,
    defServ,
    setDefServ,
    budget,
    setBudget,
    lang,
  } = useSilla();

  const [sessions, setSessions] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
      return Array.isArray(saved) ? saved : [];
    } catch {
      return [];
    }
  });
  const [activeId, setActiveId] = useState(() => `chat_${Date.now()}`);
  const [messages, setMessages] = useState([makeWelcomeMsg(lang)]);
  const [loading, setLoading] = useState(false);

  // Save current chat session to localStorage whenever messages update
  useEffect(() => {
    const userMsgs = messages.filter((m) => m.sender === "me");
    if (userMsgs.length === 0) return;

    setSessions((prev) => {
      const title = userMsgs[0].text.slice(0, 42);
      const updatedAt = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
      const idx = prev.findIndex((s) => s.id === activeId);
      const entry = { id: activeId, title, updatedAt, messages };
      const next = idx >= 0 ? prev.map((s, i) => (i === idx ? entry : s)) : [entry, ...prev].slice(0, 20);
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        // ignore quota
      }
      return next;
    });
  }, [messages, activeId]);

  const startNewChat = () => {
    setActiveId(`chat_${Date.now()}`);
    setMessages([makeWelcomeMsg(lang)]);
  };

  const loadSession = (sess) => {
    setActiveId(sess.id);
    setMessages(sess.messages || [makeWelcomeMsg(lang)]);
  };

  const deleteSession = (e, id) => {
    e.stopPropagation();
    setSessions((prev) => {
      const next = prev.filter((s) => s.id !== id);
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
      } catch {
        // ignore
      }
      return next;
    });
    if (activeId === id) {
      startNewChat();
    }
  };

  const sendPrompt = async (text) => {
    if (!text.trim() || loading) return;
    setMessages((prev) => [...prev, { sender: "me", text }]);
    setQuery("");
    setLoading(true);

    try {
      const res = await api.chatAssistant({
        message: text,
        servings: defServ,
        budgetEgp: budget,
        pantry: Object.keys(pantry || {}),
      });

      const resolvedServ = res.extracted_entities?.servings || defServ;
      if (res.extracted_entities?.servings) setDefServ(res.extracted_entities.servings);
      if (res.extracted_entities?.budget_egp) setBudget(res.extracted_entities.budget_egp);

      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text: res.reply,
          recipes: res.suggested_recipes || [],
          entities: { ...(res.extracted_entities || {}), servings: resolvedServ },
        },
      ]);
    } catch (err) {
      console.warn("Assistant error:", err);
      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text:
            lang === "ar"
              ? "تعذر الاتصال بالمساعد حالياً. يمكنك تصفح موسوعة الأكلات مباشرة!"
              : "Assistant temporarily unavailable. Please explore the Recipe Book!",
          recipes: [],
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const submit = (e) => {
    e.preventDefault();
    sendPrompt(query);
  };

  return (
    <section className="page">
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "10px", marginBottom: "4px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
          <span className="page-icon-pill">
            <ChefHat size={22} color="#fff" />
          </span>
          <h1 className="h1" style={{ margin: 0 }}>
            {lang === "ar" ? "المساعد الذكي للطبخ (RAG)" : "AI Kitchen Assistant"}
          </h1>
        </div>
        <button type="button" className="btn sm" onClick={startNewChat} style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
          <MessageSquarePlus size={15} />
          {lang === "ar" ? "محادثة جديدة" : "New Chat"}
        </button>
      </div>

      <p className="script" style={{ marginTop: "4px" }}>
        {lang === "ar"
          ? "مدعوم بالبحث الدلالي وقاعدة البيانات الحقيقية ومخزون مطبخك وسجل المحادثات"
          : "Grounded in live recipe data, your pantry, and saved chat history."}
      </p>

      {/* Explicit Servings Selector */}
      <div className="row" style={{ margin: "0.4rem 0 0.8rem", alignItems: "center", gap: "8px" }}>
        <b style={{ fontSize: "0.9rem" }}>
          {lang === "ar" ? "عدد الأفراد:" : "Servings:"}
        </b>
        {[2, 4, 6, 8].map((sv) => (
          <button
            key={sv}
            type="button"
            className={"chip" + (defServ === sv ? " on" : "")}
            style={{ padding: "4px 12px", fontSize: "0.85rem" }}
            onClick={() => setDefServ(sv)}
          >
            {sv}
          </button>
        ))}
        <input
          type="number"
          min={1}
          max={50}
          aria-label="Custom servings"
          value={defServ}
          onChange={(e) => setDefServ(Math.max(1, Math.min(50, +e.target.value || 1)))}
          style={{ width: "68px", padding: "4px 8px" }}
        />
      </div>

      {/* Saved Chat History Strip */}
      {sessions.length > 0 && (
        <div className="note" style={{ marginBottom: "1rem", padding: "0.8rem 1rem" }}>
          <b style={{ display: "inline-flex", alignItems: "center", gap: "6px", fontSize: "0.9rem", marginBottom: "6px" }}>
            <History size={15} color="var(--green)" />
            {lang === "ar" ? `سجل المحادثات السابقة (${sessions.length})` : `Chat History (${sessions.length})`}
          </b>
          <div className="chips" style={{ marginTop: "4px" }}>
            {sessions.map((s) => (
              <div
                key={s.id}
                onClick={() => loadSession(s)}
                className={"chip" + (s.id === activeId ? " on" : "")}
                style={{ display: "inline-flex", alignItems: "center", gap: "8px", fontSize: "0.82rem" }}
              >
                <span>{s.title}{s.title.length >= 42 ? "..." : ""} ({s.updatedAt})</span>
                <button
                  type="button"
                  aria-label="Delete chat"
                  onClick={(e) => deleteSession(e, s.id)}
                  style={{ background: "none", border: 0, color: s.id === activeId ? "#fff" : "#b33", cursor: "pointer", padding: 0, display: "inline-flex" }}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Quick Prompt Suggestions */}
      <div className="chips" style={{ marginBottom: "1rem" }}>
        {(QUICK_PROMPTS[lang] || QUICK_PROMPTS.en).map((qp, i) => (
          <button key={i} type="button" className="chip" onClick={() => sendPrompt(qp)} style={{ fontSize: "0.84rem" }}>
            <Sparkles size={13} style={{ verticalAlign: "middle", marginInlineEnd: "4px" }} />
            {qp}
          </button>
        ))}
      </div>

      <div className="bubbles" aria-live="polite" style={{ maxWidth: "840px" }}>
        {messages.map((m, idx) => (
          <div key={idx} className={`bubble ${m.sender}`}>
            {m.sender === "bot" && (
              <img
                src="/images/remy-avatar.jpg"
                className="mini remy-avatar"
                alt="Chef"
                style={{ borderRadius: "50%", border: "2px solid var(--gold)" }}
              />
            )}
            <div style={{ width: "100%" }}>
              <p style={{ whiteSpace: "pre-line" }}>{m.text}</p>

              {m.entities && (m.entities.servings || m.entities.budget_egp || m.entities.pantry_items_checked > 0) && (
                <div style={{ display: "flex", gap: "8px", marginTop: "8px", flexWrap: "wrap" }}>
                  {m.entities.servings && (
                    <span className="badge" style={{ background: "var(--sage)" }}>
                      {m.entities.servings} {lang === "ar" ? "أفراد" : "people"}
                    </span>
                  )}
                  {m.entities.budget_egp && (
                    <span className="badge" style={{ background: "var(--gold)" }}>
                      {m.entities.budget_egp} EGP
                    </span>
                  )}
                  {m.entities.pantry_items_checked > 0 && (
                    <span className="badge" style={{ background: "#d1fae5", color: "#065f46" }}>
                      {lang === "ar"
                        ? `تم فحص ${m.entities.pantry_items_checked} مكون بمطبخك`
                        : `${m.entities.pantry_items_checked} pantry items checked`}
                    </span>
                  )}
                </div>
              )}

              {m.recipes && m.recipes.length > 0 && (
                <div style={{ marginTop: "12px", display: "grid", gap: "10px" }}>
                  {m.recipes.map((r) => {
                    const rid = r.recipe_id || r.id;
                    const isAdded = plan.some((x) => x.id === rid);
                    const totalTime = (r.prep_time_min || 15) + (r.cook_time_min || 25);
                    return (
                      <div
                        className="found"
                        key={rid}
                        style={{ background: "#fff", padding: "10px", borderRadius: "14px", border: "1px solid rgba(19,56,40,0.08)" }}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
                          <RecipeCover recipe={r} lang={lang} density="mini" />
                          <div>
                            <b>{lang === "ar" ? r.recipe_name_ar : r.recipe_name_en}</b>
                            <div className="muted" style={{ fontSize: "0.82rem", display: "flex", gap: "8px", flexWrap: "wrap" }}>
                              <span><Clock size={12} style={{ verticalAlign: "middle" }} /> {totalTime}m</span>
                              {r.estimated_cost_egp > 0 && (
                                <span style={{ color: "var(--green)", fontWeight: 700 }}>
                                  <ShoppingBag size={12} style={{ verticalAlign: "middle" }} /> ~{r.estimated_cost_egp} EGP
                                </span>
                              )}
                            </div>
                          </div>
                        </div>

                        <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                          <Link to={`/recipe/${rid}`} className="btn sm ghost" style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
                            <Eye size={14} />
                            {lang === "ar" ? "الوصفة" : "Recipe"}
                          </Link>
                          <button
                            className="btn sm"
                            disabled={isAdded}
                            onClick={() => {
                              addRecipe(rid);
                              setServ(rid, m.entities?.servings || defServ);
                            }}
                            style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}
                          >
                            {isAdded ? <Check size={14} /> : <Plus size={14} />}
                            {isAdded ? (lang === "ar" ? "في المنظم" : "In Organizer") : (lang === "ar" ? "أضف للمنظم" : "Add to Organizer")}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        ))}

        {loading && (
          <div className="bubble bot">
            <img
              src="/images/remy-avatar.jpg"
              className="mini remy-avatar"
              alt="Chef"
              style={{ borderRadius: "50%", border: "2px solid var(--gold)" }}
            />
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <Sparkles size={18} color="var(--gold)" />
              <span>{lang === "ar" ? "المساعد الذكي يبحث في 320 وصفة ويحسب النواقص..." : "Searching 320 recipes, checking pantry, and pricing stores..."}</span>
            </div>
          </div>
        )}
      </div>

      <form className="ask" onSubmit={submit} style={{ maxWidth: "840px" }}>
        <input
          aria-label="Your craving"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={
            lang === "ar"
              ? "اكتب أكلتك، عدد الأفراد، الميزانية، أو الوقت..."
              : "Describe your dish, servings, budget, or max time..."
          }
        />
        <button className="btn" type="submit" disabled={loading} style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
          <Send size={16} />
          {lang === "ar" ? "اسأل" : "Ask"}
        </button>
      </form>
    </section>
  );
}
