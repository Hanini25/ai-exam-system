import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { errMsg } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { Spinner } from "./ui";
import Icon from "./Icon";

/** Turns **bold** and "- " bullets of an AI reply into simple formatted text. */
function Rich({ text }) {
  const lines = String(text || "").split("\n");
  const bold = (t) => t.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? <b key={i}>{part.slice(2, -2)}</b> : part);
  return (
    <div className="rich">
      {lines.map((l, i) => {
        const b = l.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)/);
        if (b) return <div key={i} className="rich-li">{bold(b[1])}</div>;
        return l.trim() ? <p key={i}>{bold(l)}</p> : null;
      })}
    </div>
  );
}

/** "R. Lakshmi" -> "Lakshmi", "System Administrator" -> "Admin" (same as the dashboard greeting). */
const firstName = (name) => (/administrator/i.test(name) ? "Admin"
  : name.split(" ").find((p) => p.replace(".", "").length > 1) || name);

/** Module 20: AI assistant (real Gemini conversation) + smart search + voice input (Web Speech API, Indian English). */
export default function Chatbot() {
  const { user } = useAuth();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const [msgs, setMsgs] = useState([
    { from: "bot", text: user.role === "student"
      ? `Hi ${firstName(user.name)}! I'm your AI assistant. Ask me anything – explain a topic, help you revise, or find released previous papers.`
      : `Hi ${firstName(user.name)}! I'm your AI assistant. Ask me anything, or ask me to find questions, papers or syllabus topics.` },
  ]);
  const onMac = !/onrender\.com$/.test(window.location.hostname);
  const [engine, setEngine] = useState(() => localStorage.getItem("aes_engine") || (onMac ? "ollama" : "gemini"));
  const [where, setWhere] = useState(null);
  const recRef = useRef(null);
  const bodyRef = useRef(null);
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;

  useEffect(() => {
    bodyRef.current?.scrollTo(0, bodyRef.current.scrollHeight);
  }, [msgs, busy]);

  // Is Ollama (this Mac, or the Mac behind the relay) reachable right now?
  useEffect(() => {
    if (!open) return;
    api.get("/ai/where").then((r) => setWhere(r.data)).catch(() => setWhere(null));
  }, [open]);

  function pickEngine(e) {
    setEngine(e);
    localStorage.setItem("aes_engine", e);
  }

  // The phone's back button / swipe closes the assistant instead of leaving the page.
  useEffect(() => {
    if (!open) return;
    window.history.pushState({ ...window.history.state, chat: true }, "");
    const onPop = () => setOpen(false);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, [open]);

  function closeChat() {
    recRef.current?.stop();
    if (window.history.state?.chat) window.history.back(); // pops our entry -> onPop closes
    else setOpen(false);
  }

  async function send(message) {
    const m = (message ?? text).trim();
    if (!m) return;
    setText("");
    setMsgs((x) => [...x, { from: "user", text: m }]);
    setBusy(true);
    try {
      const history = msgs.slice(1).slice(-8).map((x) => ({ role: x.from === "user" ? "user" : "assistant", text: x.text }));
      const r = await api.post("/chat", { message: m, summarise: true, history, engine }, { timeout: 150000 });
      setMsgs((x) => [...x, { from: "bot", text: r.data.reply || r.data.summary || `${r.data.results.length} result(s)`,
        results: r.data.results, filters: r.data.filters, engine: r.data.engine, asked: engine }]);
    } catch (e) {
      setMsgs((x) => [...x, { from: "bot", text: errMsg(e) }]);
    } finally {
      setBusy(false);
    }
  }

  function toggleMic() {
    if (!SpeechRec) return;
    if (listening) {
      recRef.current?.stop();
      return;
    }
    const rec = new SpeechRec();
    rec.lang = "en-IN";
    rec.interimResults = true;
    rec.onresult = (e) => {
      const said = Array.from(e.results).map((r) => r[0].transcript).join(" ");
      setText(said);
      if (e.results[e.results.length - 1].isFinal) send(said);
    };
    rec.onend = () => setListening(false);
    rec.onerror = () => setListening(false);
    recRef.current = rec;
    setListening(true);
    rec.start();
  }

  function openCard(c) {
    const to = c.paper_id ? `/papers/${c.paper_id}` : c.question_id ? `/questions?open=${c.question_id}` : null;
    if (!to) return;
    setOpen(false);
    nav(to, { replace: !!window.history.state?.chat });
  }

  return (
    <>
      {!open && (
        <button className="chat-fab" title="AI assistant" aria-label="Open AI assistant" onClick={() => setOpen(true)}><Icon n="chat" weight="fill" /></button>
      )}
      {open && <div className="chat-backdrop" onClick={closeChat} />}
      {open && (
        <div className="chat-panel">
          <div className="chat-head">
            <div>
              <div className="bold"><Icon n="ai" /> AI Assistant</div>
              <div className="small muted">Ask anything · searches only data you are allowed to see</div>
            </div>
            <button className="chat-close" onClick={closeChat} aria-label="Close assistant"><Icon n="x" /> Close</button>
          </div>
          <div className="engine-switch" role="group" aria-label="AI model">
            <button className={engine === "gemini" ? "on" : ""} aria-pressed={engine === "gemini"} onClick={() => pickEngine("gemini")}>
              <Icon n="cloud" /> Gemini <span className="muted small">fast</span></button>
            <button className={engine === "ollama" ? "on" : ""} aria-pressed={engine === "ollama"} onClick={() => pickEngine("ollama")}>
              <span className={`dot-live ${where?.ollama_online ? "up" : "down"}`} aria-hidden="true" />
              <Icon n="laptop" /> Ollama <span className="muted small">{where ? (where.ollama_online ? "Mac online" : "Mac offline") : "…"}</span></button>
          </div>
          {engine === "ollama" && where && !where.ollama_online && (
            <div className="engine-note small">Your Mac is offline, so Gemini will answer. Start <b>Start Exam App</b> on the Mac to use Ollama.</div>
          )}
          <div className="chat-body" ref={bodyRef}>
            {msgs.map((m, i) => (
              <div key={i} className={`msg ${m.from === "user" ? "msg-user" : "msg-bot"}`}>
                {m.from === "bot" ? <Rich text={m.text} /> : <div>{m.text}</div>}
                {m.from === "bot" && m.engine && (
                  <div className="answered-by">{m.engine === "ollama" ? "Answered by Ollama (your Mac)" : "Answered by Gemini"}
                    {m.asked === "ollama" && m.engine === "gemini" ? " · your Mac was not reachable" : ""}</div>
                )}
                {m.results?.slice(0, 12).map((c, j) => (
                  <div key={j} className="result-card" style={{ cursor: c.paper_id || c.question_id ? "pointer" : "default" }}
                    onClick={() => openCard(c)}>
                    <div style={{ display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
                      {c.title}
                    </div>
                    <div className="rc-sub">{c.subtitle}</div>
                  </div>
                ))}
                {m.results?.length > 12 && <div className="small muted mt-s">+ {m.results.length - 12} more</div>}
              </div>
            ))}
            {busy && <div className="msg msg-bot"><Spinner /> {engine === "ollama" && where?.ollama_online
              ? "Thinking on your Mac… (30–90 s)" : "Thinking…"}</div>}
          </div>
          <div className="chat-input">
            {SpeechRec && (
              <button className={`btn icon-btn mic ${listening ? "on" : ""}`} title="Voice search" aria-label="Voice search" aria-pressed={listening} onClick={toggleMic}>
                <Icon n="mic" />
              </button>
            )}
            <input className="input" placeholder={listening ? "Listening…" : "Ask anything…"} value={text}
              onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Enter" && send()} />
            <button className="btn btn-primary" onClick={() => send()} disabled={busy}>Send</button>
          </div>
        </div>
      )}
    </>
  );
}
