import { useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { errMsg } from "../../api/client";
import { Btn, Field } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import Icon from "../../components/Icon";

const DEMO = [
  ["Admin", "admin@ptlee.edu.in", "Admin@123"],
  ["Faculty", "faculty1@ptlee.edu.in", "Faculty@123"],
  ["Reviewer / HOD", "hod@ptlee.edu.in", "Reviewer@123"],
  ["Student", "student1@ptlee.edu.in", "Student@123"],
];

export default function Login() {
  const { user, login } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  async function submit(e) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email.trim(), password);
      nav(loc.state?.from || "/", { replace: true });
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-page">
      <section className="login-hero">
        <div>
          <div className="row">
            <div className="brand-logo"><Icon n="pen" weight="fill" /></div>
            <div>
              <div className="bold">P.T. Lee Chengalvaraya Naicker Polytechnic College</div>
              <div style={{ color: "#c7d6ea", fontSize: 13.5 }}>Department of Computer Engineering</div>
            </div>
          </div>
          <h1>AI-Based Question Paper Generation and CO–PO Mapping System</h1>
          <p>Generate syllabus-based papers, validate them against the blueprint, map every question to Course and
            Programme Outcomes, run online tests and measure attainment, with faculty in control at every step.</p>
          <div className="hero-points">
            {["AI drafts questions, answer keys and evaluation suggestions",
              "Blueprint validation, duplicate detection and Bloom's tagging",
              "Review & approval workflow with QR-verified final papers",
              "CO–PO attainment and student performance analytics"].map((t) => (
              <div key={t} className="hero-point"><Icon n="check" weight="bold" /><span>{t}</span></div>
            ))}
          </div>
        </div>
        <div style={{ color: "#9fb2cc", fontSize: 12 }}>Batch 2024–2027 · Final year project</div>
      </section>
      <section className="login-form-wrap">
        <form className="login-card" onSubmit={submit}>
          <div className="mobile-brand">
            <img src="/icon-192.png" alt="" width="56" height="56" />
            <div className="bold">AI Exam System</div>
            <div className="small muted">P.T. Lee Chengalvaraya Naicker Polytechnic College</div>
          </div>
          <h1>Sign in</h1>
          <p className="muted" style={{ marginTop: 6, marginBottom: 22 }}>Use your institutional account.</p>
          <div className="stack">
            <Field label="Email">
              <input className="input" type="email" autoComplete="username" value={email}
                onChange={(e) => setEmail(e.target.value)} required autoFocus />
            </Field>
            <Field label="Password">
              <input className="input" type="password" autoComplete="current-password" value={password}
                onChange={(e) => setPassword(e.target.value)} required />
            </Field>
            {error && <div className="alert alert-danger">{error}</div>}
            <Btn type="submit" className="btn-primary" busy={busy} style={{ height: 40 }}>Sign in</Btn>
          </div>
          <div className="demo-box">
            <div className="bold" style={{ marginBottom: 6 }}>Demo accounts (from seed data)</div>
            {DEMO.map(([role, e, p]) => (
              <div key={role} className="row between">
                <span className="muted">{role}</span>
                <button type="button" onClick={() => { setEmail(e); setPassword(p); }}>{e}</button>
              </div>
            ))}
          </div>
        </form>
      </section>
    </div>
  );
}
