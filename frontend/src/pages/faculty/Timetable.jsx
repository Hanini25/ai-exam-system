import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import api, { errMsg, openPdf } from "../../api/client";
import { useAuth } from "../../context/AuthContext";
import { Btn, Empty, Field, fmtDate, Loading, Modal, PageHeader, Tabs, useConfirm, useFetch, useToast } from "../../components/ui";
import Icon from "../../components/Icon";

const day = (d) => new Date(`${d}T00:00:00`).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
const nextMonday = () => {
  const d = new Date();
  d.setDate(d.getDate() + ((8 - d.getDay()) % 7 || 7));
  return d.toISOString().slice(0, 10);
};

/** New feature: clash-free exam timetable + hall seating plan. */
export default function Timetable() {
  const { id } = useParams();
  return id ? <TimetableDetail id={Number(id)} /> : <TimetableList />;
}

function TimetableList() {
  const nav = useNavigate();
  const { user } = useAuth();
  const canPlan = ["admin", "reviewer"].includes(user.role);
  const { data, loading } = useFetch("/timetables");
  const [open, setOpen] = useState(false);
  return (
    <>
      <PageHeader title="Exam timetable & seating" sub="Make a clash-free exam timetable and hall seating plans in one click">
        {canPlan && <button className="btn btn-primary" onClick={() => setOpen(true)}><Icon n="ai" /> New timetable</button>}
      </PageHeader>
      <div className="card">
        {loading ? <Loading /> : data?.length ? (
          <div className="table-wrap"><table className="table">
            <thead><tr><th>Title</th><th>Exams</th><th>Dates</th><th>Status</th><th>Created</th></tr></thead>
            <tbody>{data.map((t) => (
              <tr key={t.id} className="clickable" onClick={() => nav(`/timetable/${t.id}`)}>
                <td className="bold">{t.title}<div className="small muted">{t.exam_name}</div></td>
                <td>{t.exam_count}</td>
                <td className="small">{t.first_date ? `${day(t.first_date)} → ${day(t.last_date)}` : "-"}</td>
                <td>{t.status === "published" ? <span className="badge b-green">Published</span> : <span className="badge">Draft</span>}</td>
                <td className="small muted">{fmtDate(t.created_at, false)}</td>
              </tr>))}
            </tbody></table></div>
        ) : <Empty title="No timetables yet">{canPlan ? "Press “New timetable” to plan the next exam." : "The HOD / exam cell publishes timetables here."}</Empty>}
      </div>
      {open && <GenerateModal onClose={() => setOpen(false)} onDone={(t) => nav(`/timetable/${t.id}`)} />}
    </>
  );
}

function GenerateModal({ onClose, onDone }) {
  const toast = useToast();
  const [sems, setSems] = useState([]);
  const [f, setF] = useState({ title: "", exam_name: "End Semester Examination", semester_ids: [], start_date: nextMonday(),
    end_date: "", sessions: ["FN"], gap_days: 1, holidays: "", skip_sundays: true });
  const [halls, setHalls] = useState([{ name: "Hall 101", rows: 6, cols: 5 }, { name: "Hall 102", rows: 6, cols: 5 }]);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/semesters").then((r) => setSems(r.data)); }, []);
  const toggle = (k, v) => setF({ ...f, [k]: f[k].includes(v) ? f[k].filter((x) => x !== v) : [...f[k], v] });
  const seats = halls.reduce((n, h) => n + h.rows * h.cols, 0);

  async function go() {
    setBusy(true);
    try {
      const r = await api.post("/timetables/generate", {
        ...f, title: f.title || `${f.exam_name} ${f.start_date.slice(0, 7)}`, end_date: f.end_date || null,
        holidays: f.holidays.split(/[\s,]+/).filter(Boolean), halls });
      const warn = r.data.warnings || [];
      warn.slice(0, 3).forEach((w) => toast.error(w));
      if (warn.length > 3) toast.error(`…and ${warn.length - 3} more seating warning(s). Check the Seating plan tab.`);
      toast.success(`${r.data.exam_count} exams scheduled with no clashes`);
      onDone(r.data);
    } catch (e) { toast.error(errMsg(e)); }
    finally { setBusy(false); }
  }

  return (
    <Modal title="New exam timetable" size="lg" onClose={onClose}
      footer={<><button className="btn" onClick={onClose}>Cancel</button>
        <Btn className="btn-primary" busy={busy} disabled={!f.semester_ids.length} onClick={go}><Icon n="ai" /> Generate timetable & seating</Btn></>}>
      <div className="form-grid">
        <Field label="Exam name"><input className="input" value={f.exam_name} onChange={(e) => setF({ ...f, exam_name: e.target.value })} /></Field>
        <Field label="Title (optional)"><input className="input" value={f.title} placeholder="April 2027 End Semester" onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
        <Field label="Semesters writing this exam" className="full">
          <div className="chip-select">{sems.map((s) => (
            <button key={s.id} className={`chip ${f.semester_ids.includes(s.id) ? "on" : ""}`} onClick={() => toggle("semester_ids", s.id)}>{s.name}</button>))}</div>
        </Field>
        <Field label="First exam date"><input className="input" type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></Field>
        <Field label="Last possible date (optional)"><input className="input" type="date" value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} /></Field>
        <Field label="Sessions" hint="FN 10:00–13:00 · AN 14:00–17:00">
          <div className="chip-select">{["FN", "AN"].map((s) => (
            <button key={s} className={`chip ${f.sessions.includes(s) ? "on" : ""}`} onClick={() => f.sessions.length > 1 || !f.sessions.includes(s) ? toggle("sessions", s) : null}>{s === "FN" ? "Forenoon" : "Afternoon"}</button>))}</div>
        </Field>
        <Field label="Study holidays between exams" hint="Free days for a semester between two of its papers">
          <select className="input" value={f.gap_days} onChange={(e) => setF({ ...f, gap_days: Number(e.target.value) })}>
            {[0, 1, 2, 3].map((n) => <option key={n} value={n}>{n === 0 ? "None (exam every day)" : `${n} day${n > 1 ? "s" : ""}`}</option>)}</select>
        </Field>
        <Field label="Holidays (no exams)" hint="Dates like 2027-04-14, separated by commas">
          <input className="input" value={f.holidays} placeholder="2027-04-14, 2027-04-18" onChange={(e) => setF({ ...f, holidays: e.target.value })} /></Field>
        <label className="check" style={{ alignSelf: "end" }}><input type="checkbox" checked={f.skip_sundays} onChange={(e) => setF({ ...f, skip_sundays: e.target.checked })} /> No exams on Sundays</label>
        <div className="full">
          <div className="row between"><label className="label">Exam halls</label><span className="small muted">{seats} seats in total</span></div>
          <div className="stack-s mt-s">{halls.map((h, i) => (
            <div key={i} className="row" style={{ flexWrap: "nowrap" }}>
              <input className="input input-sm" value={h.name} onChange={(e) => setHalls(halls.map((x, k) => (k === i ? { ...x, name: e.target.value } : x)))} />
              <input className="input input-sm" type="number" min={1} max={30} style={{ width: 80 }} value={h.rows} title="Rows (benches front to back)"
                onChange={(e) => setHalls(halls.map((x, k) => (k === i ? { ...x, rows: Number(e.target.value) } : x)))} />
              <span className="small muted">rows ×</span>
              <input className="input input-sm" type="number" min={1} max={20} style={{ width: 80 }} value={h.cols} title="Columns"
                onChange={(e) => setHalls(halls.map((x, k) => (k === i ? { ...x, cols: Number(e.target.value) } : x)))} />
              <span className="small muted">cols</span>
              <button className="btn btn-ghost btn-sm" disabled={halls.length === 1} onClick={() => setHalls(halls.filter((_, k) => k !== i))} aria-label="Remove hall"><Icon n="x" /></button>
            </div>))}
            <button className="btn btn-sm" style={{ alignSelf: "flex-start" }} onClick={() => setHalls([...halls, { name: `Hall ${101 + halls.length}`, rows: 6, cols: 5 }])}>＋ Add hall</button>
          </div>
        </div>
      </div>
      <div className="alert alert-info small mt">Each semester writes at most one paper a day. When two semesters write in the same session, their students sit in alternate columns so neighbours never have the same paper.</div>
    </Modal>
  );
}

function TimetableDetail({ id }) {
  const nav = useNavigate();
  const toast = useToast();
  const confirm = useConfirm();
  const { user } = useAuth();
  const canPlan = ["admin", "reviewer"].includes(user.role);
  const { data, setData, loading, error } = useFetch(`/timetables/${id}`);
  const [tab, setTab] = useState("timetable");
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState(null);

  const byDay = useMemo(() => {
    const m = {};
    (data?.slots || []).forEach((s) => { (m[s.date] ||= []).push(s); });
    return Object.entries(m).sort();
  }, [data]);
  const sessions = useMemo(() => Object.keys(data?.seating || {})
    .sort((a, b) => a.slice(0, 10).localeCompare(b.slice(0, 10)) || (a.endsWith("FN") ? -1 : 1)), [data]);
  const [sessKey, setSessKey] = useState(null);
  useEffect(() => { if (sessions.length && !sessions.includes(sessKey)) setSessKey(sessions[0]); }, [sessions, sessKey]);

  if (loading) return <Loading />;
  if (error) return <div className="alert alert-danger">{error}</div>;

  async function act(key, fn, ok) {
    setBusy(key);
    try { const r = await fn(); if (r?.data) setData(r.data); if (ok) toast.success(ok); r?.data?.warnings?.slice(0, 3).forEach((w) => toast.error(w)); }
    catch (e) { toast.error(errMsg(e)); }
    finally { setBusy(null); }
  }
  async function remove() {
    if (!(await confirm({ title: "Delete timetable", danger: true, confirmText: "Delete", message: `Delete “${data.title}”?` }))) return;
    await api.delete(`/timetables/${id}`);
    nav("/timetable");
  }
  function saveSlot() {
    const slots = data.slots.map((s) => (s.subject_id === editing.subject_id ? editing : s));
    act("slot", () => api.put(`/timetables/${id}`, { slots }), "Timetable updated");
    setEditing(null);
  }

  const sess = data.seating?.[sessKey];
  return (
    <>
      <PageHeader title={data.title} crumb="Exam timetable & seating" sub={`${data.exam_name} · ${data.exam_count} exams`}>
        <button className="btn" onClick={() => openPdf(`/timetables/${id}/pdf`)}><Icon n="download" /> PDF (timetable + seating)</button>
        {canPlan && <button className="btn btn-danger" onClick={remove}>Delete</button>}
        {canPlan && <Btn className={data.status === "published" ? "" : "btn-primary"} busy={busy === "pub"}
          onClick={() => act("pub", () => api.post(`/timetables/${id}/publish`), data.status === "published" ? "Moved back to draft" : "Published · students and staff were notified")}>
          {data.status === "published" ? "Unpublish" : <><Icon n="megaphone" /> Publish to students</>}</Btn>}
      </PageHeader>
      {data.problems?.length > 0 && <div className="alert alert-danger mb"><Icon n="warning" /> <span>{data.problems.join(" · ")}</span></div>}
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "timetable", label: "Timetable" }, { key: "seating", label: "Seating plan" }]} />
      {tab === "timetable" && (
        <div className="card">
          {byDay.map(([d, slots]) => (
            <div className="tt-day" key={d}>
              <div className="tt-date"><b>{day(d)}</b><span>{d}</span></div>
              <div className="tt-slots">{slots.map((s) => (
                <div key={s.subject_id} className={`tt-slot ${s.session === "AN" ? "an" : ""}`}>
                  <div className="row between"><span className="small bold">{s.session} · {s.start}–{s.end}</span>
                    {canPlan && <button className="btn btn-ghost btn-xs" onClick={() => setEditing({ ...s })} aria-label="Edit exam slot"><Icon n="edit" /></button>}</div>
                  <div className="bold">{s.subject_name}</div>
                  <div className="code">{s.subject_code} · {s.semester_name || `Sem ${s.semester}`}</div>
                </div>))}</div>
            </div>))}
          {!byDay.length && <Empty title="No exams scheduled" />}
        </div>
      )}
      {tab === "seating" && (
        <div className="stack">
          <div className="row">
            <select className="input" style={{ width: 300 }} value={sessKey || ""} onChange={(e) => setSessKey(e.target.value)}>
              {sessions.map((k) => { const [d, s] = k.split("|"); return <option key={k} value={k}>{day(d)} · {s} · {data.seating[k].papers.join(" + ")}</option>; })}
            </select>
            {sess && <span className="small muted">{sess.candidates} candidates</span>}
          </div>
          {sess && (
            <div className="row small">{sess.papers.map((p, i) => <span key={p} className={`seat g${i % 4}`} style={{ minWidth: 0 }}>{p}</span>)}</div>
          )}
          {sess?.plans.filter((p) => p.filled).map((p) => (
            <div className="card card-pad" key={p.hall}>
              <div className="row between mb"><h3>{p.hall}</h3><span className="small muted">{p.filled} / {p.rows * p.cols} seats used</span></div>
              <div className="front-desk">Front · invigilator desk</div>
              <div className="seat-grid" style={{ gridTemplateColumns: `repeat(${p.cols}, minmax(78px, 1fr))` }}>
                {p.seats.flatMap((row, r) => row.map((x, c) => (
                  <div key={`${r}-${c}`} className={`seat ${x ? `g${sess.papers.indexOf(x.subject_code) % 4}` : "empty"}`}>
                    <span className="muted">{String.fromCharCode(65 + c)}{r + 1}</span>
                    {x ? <><b>{x.register_no}</b>{x.subject_code}</> : <b>–</b>}
                  </div>)))}
              </div>
            </div>))}
          {sess && !sess.plans.some((p) => p.filled) && <Empty title="No students to seat">Set the students' semester on the Users page so they are seated.</Empty>}
        </div>
      )}
      {editing && (
        <Modal title={`Move ${editing.subject_code}`} onClose={() => setEditing(null)}
          footer={<><button className="btn" onClick={() => setEditing(null)}>Cancel</button><Btn className="btn-primary" busy={busy === "slot"} onClick={saveSlot}>Save</Btn></>}>
          <div className="form-grid">
            <Field label="Date"><input className="input" type="date" value={editing.date} onChange={(e) => setEditing({ ...editing, date: e.target.value })} /></Field>
            <Field label="Session"><select className="input" value={editing.session}
              onChange={(e) => setEditing({ ...editing, session: e.target.value, start: "", end: "" })}>
              <option value="FN">Forenoon (10:00–13:00)</option><option value="AN">Afternoon (14:00–17:00)</option></select></Field>
          </div>
          <p className="small muted mt-s">Clashes are checked when you save. The seating plan is rebuilt automatically.</p>
        </Modal>
      )}
    </>
  );
}
