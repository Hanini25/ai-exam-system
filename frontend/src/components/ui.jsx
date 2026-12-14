import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import api, { errMsg } from "../api/client";
import Icon from "./Icon";

/* ------------------------------------------------------------------ toasts */
const ToastCtx = createContext(null);

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((text, type = "info") => {
    const id = Math.random();
    setItems((x) => [...x, { id, text, type }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), type === "error" ? 6000 : 3500);
  }, []);
  const api_ = { success: (t) => push(t, "success"), error: (t) => push(t, "error"), info: (t) => push(t, "info") };
  return (
    <ToastCtx.Provider value={api_}>
      {children}
      <div className="toasts">
        {items.map((t) => (
          <div key={t.id} className={`toast toast-${t.type}`}>{t.text}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
export const useToast = () => useContext(ToastCtx);

/* ------------------------------------------------------------------ confirm dialog */
const ConfirmCtx = createContext(null);

export function ConfirmProvider({ children }) {
  const [state, setState] = useState(null);
  const confirm = useCallback(
    (opts) => new Promise((resolve) => setState({ ...opts, resolve })),
    []
  );
  const close = (v) => {
    state?.resolve(v);
    setState(null);
  };
  return (
    <ConfirmCtx.Provider value={confirm}>
      {children}
      {state && (
        <Modal title={state.title || "Please confirm"} onClose={() => close(false)}
          footer={<>
            <button className="btn" onClick={() => close(false)}>Cancel</button>
            <button className={`btn ${state.danger ? "btn-danger" : "btn-primary"}`} onClick={() => close(true)}>
              {state.confirmText || "Confirm"}
            </button>
          </>}>
          <p>{state.message}</p>
        </Modal>
      )}
    </ConfirmCtx.Provider>
  );
}
export const useConfirm = () => useContext(ConfirmCtx);

/* ------------------------------------------------------------------ data loading hook */
export function useFetch(url, deps = []) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(!!url);
  const [error, setError] = useState(null);
  const alive = useRef(true);
  const load = useCallback(async () => {
    if (!url) return;
    setLoading(true);
    setError(null);
    try {
      const r = await api.get(url);
      if (alive.current) setData(r.data);
    } catch (e) {
      if (alive.current) setError(errMsg(e));
    } finally {
      if (alive.current) setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [url, ...deps]);
  useEffect(() => {
    alive.current = true;
    load();
    return () => {
      alive.current = false;
    };
  }, [load]);
  return { data, setData, loading, error, reload: load };
}

/** Wraps an async action with loading state + toast on error. */
export function useAction() {
  const toast = useToast();
  const [busy, setBusy] = useState(null);
  const run = useCallback(
    async (key, fn, successText) => {
      setBusy(key);
      try {
        const out = await fn();
        if (successText) toast.success(successText);
        return out;
      } catch (e) {
        toast.error(errMsg(e));
        return undefined;
      } finally {
        setBusy(null);
      }
    },
    [toast]
  );
  return [busy, run];
}

/* ------------------------------------------------------------------ small components */
export function Spinner() {
  return <span className="spinner" />;
}

export function Loading({ text = "Loading..." }) {
  return <div className="loading-block"><Spinner /> {text}</div>;
}

export function ErrorBox({ error, onRetry }) {
  if (!error) return null;
  return (
    <div className="alert alert-danger row between">
      <span>{error}</span>
      {onRetry && <button className="btn btn-sm" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export function Empty({ title = "Nothing here yet", children }) {
  return (
    <div className="empty">
      <Icon n="notepad" className="empty-ico" />
      <div className="empty-title">{title}</div>
      {children && <div>{children}</div>}
    </div>
  );
}

export function Btn({ busy, children, className = "", ...props }) {
  return (
    <button className={`btn ${className}`} disabled={busy || props.disabled} {...props}>
      {busy && <Spinner />} {children}
    </button>
  );
}

export function Modal({ title, children, footer, onClose, size }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose?.();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && onClose?.()}>
      <div className={`modal ${size === "lg" ? "modal-lg" : ""}`} role="dialog" aria-modal="true">
        <div className="modal-head">
          <h2>{title}</h2>
          <button className="btn btn-ghost icon-btn" onClick={onClose} aria-label="Close"><Icon n="x" /></button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function PageHeader({ title, sub, crumb, children }) {
  return (
    <div className="page-head">
      <div>
        {crumb && <div className="crumb">{crumb}</div>}
        <h1>{title}</h1>
        {sub && <div className="sub">{sub}</div>}
      </div>
      {children && <div className="row">{children}</div>}
    </div>
  );
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="tabs">
      {tabs.map((t) => (
        <button key={t.key} className={`tab ${value === t.key ? "active" : ""}`} onClick={() => onChange(t.key)}>
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function Pagination({ page, pages, total, onPage }) {
  if (!total) return null;
  return (
    <div className="pager">
      <span>{total} record(s)</span>
      <div className="row">
        <button className="btn btn-sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>‹ Prev</button>
        <span>Page {page} of {Math.max(1, pages)}</span>
        <button className="btn btn-sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next ›</button>
      </div>
    </div>
  );
}

export function Field({ label, hint, children, className = "" }) {
  return (
    <div className={`field ${className}`}>
      {label && <label>{label}</label>}
      {children}
      {hint && <span className="hint">{hint}</span>}
    </div>
  );
}

export function Stat({ label, value, note }) {
  return (
    <div className="card stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      {note && <div className="stat-note">{note}</div>}
    </div>
  );
}

/* ------------------------------------------------------------------ badges */
const STATUS = {
  draft: ["Draft", ""], under_review: ["Under review", "b-amber"], approved: ["Approved", "b-green"],
  rejected: ["Rejected", "b-red"], submitted: ["Awaiting evaluation", "b-amber"], evaluated: ["Evaluated", "b-green"],
  in_progress: ["In progress", "b-blue"], open: ["Open", "b-green"], upcoming: ["Upcoming", "b-blue"],
  closed: ["Closed", ""], pending: ["Pending", "b-amber"],
};
// Paper / script states are shown as an examiner's rubber stamp; live states (open, upcoming ...) as tags.
const STAMPED = new Set(["draft", "under_review", "approved", "rejected", "submitted", "evaluated"]);
export function StatusBadge({ status }) {
  const [label, cls] = STATUS[status] || [status, ""];
  if (STAMPED.has(status)) return <span className={`stamp st-${status}`}>{label}</span>;
  return <span className={`badge ${cls}`}>{label}</span>;
}

const DIFF = { Easy: "b-green", Medium: "b-amber", Hard: "b-red" };
export const DiffBadge = ({ value }) => <span className={`badge ${DIFF[value] || ""}`}>{value}</span>;
export const BloomBadge = ({ value }) => <span className="badge b-cyan">{value}</span>;
export const SourceBadge = ({ value }) =>
  value === "AI" ? <span className="badge b-purple"><Icon n="ai" /> AI</span> : <span className="badge">{value}</span>;
export const TypeLabel = { mcq: "MCQ", short: "Short", long: "Long", fill: "Fill-in" };

/* ------------------------------------------------------------------ question view */
export function QuestionText({ q, showAnswer = false }) {
  return (
    <div>
      <pre className="q-text">{q.text}</pre>
      {q.options && q.options.length > 0 && (
        <ul className="options">
          {q.options.map((o, i) => (
            <li key={i} className={showAnswer && i === q.correct_option ? "correct" : ""}>
              ({"abcdefgh"[i]}) {o} {showAnswer && i === q.correct_option ? "✓" : ""}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function QuestionMeta({ q }) {
  return (
    <div className="q-meta">
      <span className="badge">{TypeLabel[q.type] || q.type}</span>
      <span className="badge">{q.marks} mark{q.marks > 1 ? "s" : ""}</span>
      {q.unit_no && <span className="badge">Unit {q.unit_no}</span>}
      {q.co_code ? <span className="badge b-blue">{q.co_code}</span> : <span className="badge b-red">No CO</span>}
      <DiffBadge value={q.difficulty} />
      <BloomBadge value={q.bloom_level} />
      <SourceBadge value={q.source} />
      {q.status === "draft" && <span className="badge b-amber">Draft – needs review</span>}
      {q.has_answer_key === false && <span className="badge b-red">No answer key</span>}
    </div>
  );
}

export function fmtDate(iso, withTime = true) {
  if (!iso) return "-";
  const d = new Date(iso);
  return withTime
    ? d.toLocaleString("en-IN", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export const AI_NOTE = "AI output is only a suggestion. Please review and edit before saving or approving.";
