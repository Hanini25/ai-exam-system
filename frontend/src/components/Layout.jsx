import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import api, { errMsg } from "../api/client";
import { useAuth } from "../context/AuthContext";
import Chatbot from "./Chatbot";
import { Btn, Field, Modal, useToast } from "./ui";

const MENUS = {
  admin: [
    ["Overview", [["/", "▦", "Dashboard"]]],
    ["Configuration", [["/admin/users", "👤", "Users"], ["/admin/academic", "🏛", "Academic setup"],
      ["/subjects", "📚", "Subjects & syllabus"], ["/admin/templates", "📐", "Exam blueprints"],
      ["/admin/settings", "⚙", "Settings"], ["/admin/database", "☁️", "Cloud database"]]],
    ["Examinations", [["/questions", "❓", "Question bank"], ["/papers", "📄", "Question papers"],
      ["/tests", "🖥", "Online tests"], ["/analytics", "📊", "CO-PO attainment"]]],
    ["Security", [["/documents", "🔒", "Documents"], ["/admin/audit", "🧾", "Audit logs"]]],
  ],
  faculty: [
    ["Overview", [["/", "▦", "Dashboard"]]],
    ["Preparation", [["/subjects", "📚", "Subjects & syllabus"], ["/questions", "❓", "Question bank"],
      ["/papers/generate", "✦", "Generate paper"], ["/papers", "📄", "My question papers"]]],
    ["Assessment", [["/tests", "🖥", "Online tests"], ["/evaluation", "✔", "Evaluation"], ["/scripts", "📷", "Answer sheets (AI)"],
      ["/analytics", "📊", "Attainment & analytics"]]],
    ["Records", [["/documents", "🔒", "Documents"]]],
  ],
  reviewer: [
    ["Overview", [["/", "▦", "Dashboard"]]],
    ["Review", [["/papers?status=under_review", "📝", "Pending reviews"], ["/papers", "📄", "All papers"],
      ["/questions", "❓", "Question bank"], ["/subjects", "📚", "Subjects & CO-PO"]]],
    ["Reports", [["/analytics", "📊", "Attainment & analytics"], ["/documents", "🔒", "Documents"]]],
  ],
  student: [
    ["Overview", [["/", "▦", "Dashboard"]]],
    ["Tests", [["/my/tests", "🖥", "My tests"], ["/my/practice", "🎯", "Practice"], ["/my/papers", "📄", "Question papers"], ["/my/results", "🏅", "My results"]]],
  ],
};

export default function Layout() {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [pwOpen, setPwOpen] = useState(false);
  const [phoneOpen, setPhoneOpen] = useState(false);
  const [drawer, setDrawer] = useState(false); // mobile menu
  const loc = useLocation();
  useEffect(() => setDrawer(false), [loc.pathname, loc.search]);
  const initials = user.name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();
  // Back button on every page except the dashboard and the live exam screen (students must Submit there)
  const inExam = /^\/my\/tests\/\d+/.test(loc.pathname);
  const showBack = loc.pathname !== "/" && !inExam;
  const goBack = () => (window.history.state && window.history.state.idx > 0 ? nav(-1) : nav("/"));

  return (
    <div className="app">
      {drawer && <div className="drawer-back" onClick={() => setDrawer(false)} />}
      <aside className={`sidebar ${drawer ? "open" : ""}`}>
        <div className="brand">
          <div className="brand-logo">AI</div>
          <div>
            <div className="brand-title">Smart Exam System</div>
            <div className="brand-sub">PTLCNPC · Computer Engg.</div>
          </div>
        </div>
        <nav className="nav">
          {MENUS[user.role].map(([group, links]) => (
            <div key={group}>
              <div className="nav-group">{group}</div>
              {links.map(([to, ico, label]) => (
                <NavLink key={to} to={to} end={to === "/" || to === "/papers"}>
                  <span className="nav-ico">{ico}</span> {label}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-foot">AI assists · Faculty decide</div>
      </aside>
      <div className="main">
        <header className="topbar">
          <button className="menu-btn" aria-label="Open menu" onClick={() => setDrawer(true)}>☰</button>
          {showBack && (
            <button className="back-btn" onClick={goBack} aria-label="Go back">
              <span aria-hidden="true">‹</span><span className="back-label">Back</span>
            </button>
          )}
          <div className="topbar-college">P.T. Lee Chengalvaraya Naicker Polytechnic College</div>
          <div className="topbar-app">AI Exam System</div>
          <div className="topbar-right" style={{ position: "relative" }}>
            <div className="user-chip" onClick={() => setMenuOpen((v) => !v)}>
              <div className="avatar">{initials}</div>
              <div>
                <div className="user-name">{user.name}</div>
                <div className="user-role">{user.role === "reviewer" ? "Reviewer / HOD" : user.role}</div>
              </div>
            </div>
            {menuOpen && <div className="menu-backdrop" onClick={() => setMenuOpen(false)} />}
            {menuOpen && (
              <div className="card" style={{ position: "absolute", right: 0, top: 48, width: 200, padding: 6, zIndex: 31 }}
                onMouseLeave={() => setMenuOpen(false)}>
                <button className="btn btn-ghost" style={{ width: "100%", justifyContent: "flex-start" }}
                  onClick={() => { setPwOpen(true); setMenuOpen(false); }}>🔑 Change password</button>
                {/^(localhost|127\.|192\.168\.|10\.|172\.)/.test(window.location.hostname) && (
                  <button className="btn btn-ghost" style={{ width: "100%", justifyContent: "flex-start" }}
                    onClick={() => { setPhoneOpen(true); setMenuOpen(false); }}>📱 Open on phone</button>)}
                <button className="btn btn-ghost" style={{ width: "100%", justifyContent: "flex-start" }}
                  onClick={async () => { await logout(); nav("/login"); }}>↩ Log out</button>
              </div>
            )}
          </div>
        </header>
        <main className="content">
          <Outlet />
        </main>
      </div>
      <Chatbot />
      {pwOpen && <ChangePassword onClose={() => setPwOpen(false)} />}
      {phoneOpen && <PhoneLink onClose={() => setPhoneOpen(false)} />}
    </div>
  );
}

/** QR code + link so a phone on the same Wi-Fi can open this app (and add it to the home screen). */
function PhoneLink({ onClose }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => {
    api.get("/system/phone-link", { params: { port: window.location.port || "" } }).then((r) => setD(r.data)).catch((e) => setErr(errMsg(e)));
  }, []);
  return (
    <Modal title="Open on your phone" onClose={onClose} footer={<button className="btn" onClick={onClose}>Close</button>}>
      {err && <div className="alert alert-danger">{err}</div>}
      {!d && !err && <p className="muted">Finding this Mac on your Wi-Fi…</p>}
      {d && (
        <div style={{ textAlign: "center" }}>
          {d.public_url ? (
            <>
              <div className="badge b-green">🌍 Works on ANY network (mobile data, any Wi-Fi)</div>
              <p>Scan with the phone camera:</p>
              <img src={d.public_qr} alt="QR code – internet link" style={{ width: 210, height: 210, imageRendering: "pixelated" }} />
              <p style={{ wordBreak: "break-all" }}><b>{d.public_url}</b></p>
              <p className="small muted">Works while this Mac is on and connected to the internet. The link changes when the Mac restarts – open this window again for the new one.</p>
            </>
          ) : <div className="alert alert-info small">The internet link is starting… close and open this window again in a few seconds. (Same-Wi-Fi link below.)</div>}
          {d.url && (
            <details className="mt-s" open={!d.public_url}>
              <summary className="link small">📶 Same Wi-Fi link (faster)</summary>
              <img src={d.qr} alt="QR code – Wi-Fi link" style={{ width: 150, height: 150, imageRendering: "pixelated" }} />
              <div><b>{d.url}</b></div>
            </details>
          )}
          <p className="small muted mt-s">To install: iPhone Share → <b>Add to Home Screen</b>; Android ⋮ → <b>Add to Home screen</b>.</p>
        </div>
      )}
    </Modal>
  );
}

function ChangePassword({ onClose }) {
  const toast = useToast();
  const [f, setF] = useState({ old_password: "", new_password: "", confirm: "" });
  const [busy, setBusy] = useState(false);
  async function save() {
    if (f.new_password !== f.confirm) return toast.error("New passwords do not match");
    setBusy(true);
    try {
      await api.post("/auth/change-password", { old_password: f.old_password, new_password: f.new_password });
      toast.success("Password changed");
      onClose();
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title="Change password" onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button>
        <Btn className="btn-primary" busy={busy} onClick={save}>Save</Btn></>}>
      <div className="stack">
        <Field label="Current password"><input className="input" type="password" value={f.old_password}
          onChange={(e) => setF({ ...f, old_password: e.target.value })} /></Field>
        <Field label="New password" hint="At least 8 characters"><input className="input" type="password"
          value={f.new_password} onChange={(e) => setF({ ...f, new_password: e.target.value })} /></Field>
        <Field label="Confirm new password"><input className="input" type="password" value={f.confirm}
          onChange={(e) => setF({ ...f, confirm: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}
