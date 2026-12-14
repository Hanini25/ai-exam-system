import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../api/client";
import Icon from "./Icon";

const ICONS = { review: "review", approved: "checkCircle", rejected: "undo", test: "desktop", results: "medal", badge: "trophy", timetable: "calendar" };

function ago(iso) {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)} d ago`;
  return new Date(iso).toLocaleDateString();
}

/** Notifications centre: bell with unread count; checks every 45 s and when the tab is opened again. */
export default function NotificationBell() {
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(0);
  const [items, setItems] = useState(null);
  const timer = useRef(null);

  const refreshCount = useCallback(() => {
    if (document.hidden) return;
    api.get("/notifications/count").then((r) => setUnread(r.data.unread)).catch(() => {});
  }, []);
  const load = useCallback(() => {
    api.get("/notifications", { params: { limit: 40 } }).then((r) => { setItems(r.data.items); setUnread(r.data.unread); })
      .catch(() => setItems([]));
  }, []);

  useEffect(() => {
    refreshCount();
    timer.current = setInterval(refreshCount, 45000);
    document.addEventListener("visibilitychange", refreshCount);
    return () => { clearInterval(timer.current); document.removeEventListener("visibilitychange", refreshCount); };
  }, [refreshCount]);
  useEffect(() => { if (open) load(); }, [open, load]);

  async function openNote(n) {
    if (!n.read) {
      api.post(`/notifications/${n.id}/read`).catch(() => {});
      setItems((xs) => xs.map((x) => (x.id === n.id ? { ...x, read: true } : x)));
      setUnread((u) => Math.max(0, u - 1));
    }
    setOpen(false);
    if (n.link) nav(n.link);
  }
  async function readAll() {
    await api.post("/notifications/read-all").catch(() => {});
    setItems((xs) => (xs || []).map((x) => ({ ...x, read: true })));
    setUnread(0);
  }
  async function remove(e, n) {
    e.stopPropagation();
    await api.delete(`/notifications/${n.id}`).catch(() => {});
    setItems((xs) => xs.filter((x) => x.id !== n.id));
    if (!n.read) setUnread((u) => Math.max(0, u - 1));
  }

  return (
    <div style={{ position: "relative" }}>
      <button className="icon-round" aria-label={`Notifications${unread ? `, ${unread} unread` : ""}`} onClick={() => setOpen((v) => !v)}>
        <Icon n="bell" />{unread > 0 && <span className="bell-count">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && <div className="menu-backdrop" onClick={() => setOpen(false)} />}
      {open && (
        <div className="card notif-panel" role="dialog" aria-label="Notifications">
          <div className="card-head" style={{ padding: "10px 14px" }}>
            <b>Notifications</b>
            {unread > 0 && <button className="btn btn-ghost btn-xs" onClick={readAll}>Mark all as read</button>}
          </div>
          <div className="notif-list">
            {items === null && <div className="loading-block"><span className="spinner" /></div>}
            {items && items.length === 0 && (
              <div className="empty"><Icon n="bellOff" style={{ width: 32, height: 32 }} /><div className="empty-title">You're all caught up</div>
                Reviews, approvals, tests, results and badges will appear here.</div>
            )}
            {items && items.map((n) => (
              <div key={n.id} className={`notif ${n.read ? "" : "unread"}`} onClick={() => openNote(n)}>
                <div className="notif-ico"><Icon n={ICONS[n.kind] || "bell"} /></div>
                <div style={{ minWidth: 0 }}>
                  <div className="notif-title">{n.title}</div>
                  {n.body && <div className="notif-body">{n.body}</div>}
                  <div className="notif-time">{ago(n.created_at)}</div>
                </div>
                <button className="btn btn-ghost btn-xs" aria-label="Delete notification" onClick={(e) => remove(e, n)}><Icon n="x" /></button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
