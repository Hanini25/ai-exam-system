import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api from "../../api/client";
import { sortSubjects } from "../../components/SubjectSelect";
import { Btn, Empty, Field, PageHeader, Tabs, fmtDate, useAction, useConfirm, useFetch } from "../../components/ui";
import Icon from "../../components/Icon";

const MARKS = [10, 20, 25, 50, 75, 100];
const PATTERN = {
  10: "4 MCQ × 1 + 3 short × 2",
  20: "5 MCQ × 1 + 5 short × 2 + 1 long × 5",
  25: "5 MCQ × 1 + 5 short × 2 + 2 long × 5",
  50: "10 MCQ × 1 + 5 short × 2 + 3 long × 10",
  75: "10 MCQ × 1 + 5 short × 3 + 5 long × 10",
  100: "10 MCQ × 1 + 10 short × 3 + 4 long × 15",
};

/** Module 13: self-practice. Students pick a subject and total marks; AI builds a full practice
 *  paper, marks it and explains the answers. A quick MCQ drill from the question bank is also offered. */
export default function Practice() {
  const [tab, setTab] = useState("ai");
  const { data: subjects } = useFetch("/student/subjects");
  const { data: tests } = useFetch("/student/tests");
  const history = useFetch("/student/ai-practice");
  const sorted = useMemo(() => sortSubjects(subjects || []), [subjects]);
  const practiceTests = tests?.filter((t) => t.is_practice && !t.submitted) || [];

  return (
    <>
      <PageHeader title="Practice" sub="Make your own practice paper with AI, write the answers and get marks with feedback instantly." />
      {practiceTests.length > 0 && (
        <div className="card card-pad mb row">
          <b>Practice tests from your faculty:</b>
          {practiceTests.map((t) => <Link key={t.id} className="btn btn-sm" to={`/my/tests/${t.id}`}>{t.title}</Link>)}
        </div>
      )}
      <Tabs value={tab} onChange={setTab} tabs={[
        { key: "ai", label: "AI practice paper" },
        { key: "drill", label: "Quick MCQ drill" },
        { key: "history", label: `My practice papers${history.data?.length ? ` (${history.data.length})` : ""}` },
      ]} />
      {tab === "ai" && <AIPaperForm subjects={sorted} />}
      {tab === "drill" && <McqDrill subjects={sorted} />}
      {tab === "history" && <History h={history} />}
    </>
  );
}

function AIPaperForm({ subjects }) {
  const nav = useNavigate();
  const [busy, run] = useAction();
  const [f, setF] = useState({ subject_id: "", total_marks: 25, difficulty: "", style: "exam", units: [] });
  useEffect(() => {
    if (subjects.length && !f.subject_id) setF((x) => ({ ...x, subject_id: subjects[0].id }));
  }, [subjects, f.subject_id]);
  const subject = subjects.find((s) => s.id === Number(f.subject_id));
  const toggleUnit = (no) => setF({ ...f, units: f.units.includes(no) ? f.units.filter((u) => u !== no) : [...f.units, no] });

  async function create() {
    const r = await run("make", () => api.post("/student/ai-practice", {
      subject_id: Number(f.subject_id), total_marks: Number(f.total_marks), style: f.style,
      difficulty: f.difficulty || null, unit_nos: f.units.length ? f.units : null,
    }));
    if (r) nav(`/my/practice/${r.data.id}`);
  }

  return (
    <div className="card card-pad practice-form">
      <div className="grid g2">
        <Field label="Subject">
          <select className="input" value={f.subject_id} onChange={(e) => setF({ ...f, subject_id: e.target.value, units: [] })}>
            {subjects.map((s) => <option key={s.id} value={s.id}>{s.semester ? `Sem ${s.semester.replace("Semester ", "")} · ` : ""}{s.name} ({s.code})</option>)}
          </select>
        </Field>
        <Field label="Difficulty">
          <select className="input" value={f.difficulty} onChange={(e) => setF({ ...f, difficulty: e.target.value })}>
            <option value="">Mixed (like a real exam)</option>{["Easy", "Medium", "Hard"].map((d) => <option key={d}>{d}</option>)}
          </select>
        </Field>
      </div>

      <Field label="Paper type">
        <div className="chip-row">
          <button type="button" className={`chip ${f.style === "exam" ? "on" : ""}`} onClick={() => setF({ ...f, style: "exam" })}><Icon n="review" /> Full exam pattern</button>
          <button type="button" className={`chip ${f.style === "mcq_only" ? "on" : ""}`} onClick={() => setF({ ...f, style: "mcq_only" })}><Icon n="list" /> MCQ only</button>
        </div>
      </Field>

      <Field label="Total marks" hint={f.style === "exam" ? `Pattern: ${PATTERN[f.total_marks]}` : `${Math.min(30, Math.max(5, f.total_marks))} MCQs × 1 mark`}>
        <div className="chip-row">
          {MARKS.map((m) => <button type="button" key={m} className={`chip ${Number(f.total_marks) === m ? "on" : ""}`} onClick={() => setF({ ...f, total_marks: m })}>{m}</button>)}
        </div>
      </Field>

      {subject?.units?.length > 0 && (
        <Field label="Units" hint={f.units.length ? `${f.units.length} unit(s) selected` : "All units (tap to choose only some)"}>
          <div className="chip-row">
            {subject.units.map((u) => (
              <button type="button" key={u.id} className={`chip ${f.units.includes(u.unit_no) ? "on" : ""}`} onClick={() => toggleUnit(u.unit_no)} title={u.title}>
                Unit {u.unit_no}<span className="chip-sub">{u.title}</span>
              </button>
            ))}
          </div>
        </Field>
      )}

      <div className="row mt">
        <Btn className="btn-primary" busy={busy === "make"} disabled={!f.subject_id} onClick={create}>
          {busy === "make" ? "AI is preparing your paper…" : <><Icon n="ai" /> Generate my practice paper</>}
        </Btn>
        <span className="muted small">Takes about 10–30 seconds. Answers are shown only after you submit.</span>
      </div>
    </div>
  );
}

function History({ h }) {
  const confirm = useConfirm();
  const [, run] = useAction();
  if (!h.data) return null;
  if (!h.data.length) return <Empty title="No practice papers yet">Make one in the “AI practice paper” tab.</Empty>;
  const done = h.data.filter((p) => p.status === "submitted" && p.score != null);
  const avg = done.length ? Math.round(done.reduce((a, p) => a + (100 * p.score) / p.total_marks, 0) / done.length) : null;
  async function del(p) {
    if (!(await confirm({ message: `Delete this practice paper (${p.subject})?`, danger: true }))) return;
    if (await run("del", () => api.delete(`/student/ai-practice/${p.id}`))) h.reload();
  }
  return (
    <>
      {avg != null && <div className="alert alert-info mb">Average score in {done.length} practice paper(s): <b>{avg}%</b></div>}
      <div className="card table-wrap">
        <table className="table">
          <thead><tr><th>Subject</th><th>Marks</th><th>Made</th><th>Status</th><th>Score</th><th /></tr></thead>
          <tbody>
            {h.data.map((p) => (
              <tr key={p.id}>
                <td><b>{p.subject}</b><div className="muted small">{p.difficulty} · {p.source === "AI" ? "AI generated" : p.source}</div></td>
                <td>{p.total_marks}</td>
                <td className="small">{fmtDate(p.created_at)}</td>
                <td>{p.status === "submitted" ? <span className="badge b-green">Checked</span> : <span className="badge b-amber">Not finished</span>}</td>
                <td>{p.score != null ? <b>{p.score} / {p.total_marks}</b> : "—"}</td>
                <td className="row" style={{ justifyContent: "flex-end" }}>
                  <Link className="btn btn-sm" to={`/my/practice/${p.id}`}>{p.status === "submitted" ? "View result" : "Continue"}</Link>
                  <button className="btn btn-sm btn-ghost" onClick={() => del(p)} title="Delete" aria-label="Delete practice paper"><Icon n="trash" /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** Quick drill: approved MCQs from the question bank with instant right/wrong feedback. */
function McqDrill({ subjects }) {
  const [f, setF] = useState({ subject_id: "", unit_id: "", difficulty: "", count: 10 });
  const [qs, setQs] = useState(null);
  const [res, setRes] = useState({});
  const [busy, run] = useAction();
  useEffect(() => {
    if (subjects.length && !f.subject_id) setF((x) => ({ ...x, subject_id: subjects[0].id }));
  }, [subjects, f.subject_id]);
  const subject = subjects.find((s) => s.id === Number(f.subject_id));
  const score = Object.values(res).filter((r) => r.correct).length;

  async function start() {
    const r = await run("start", () => api.post("/student/practice", { subject_id: Number(f.subject_id), unit_id: f.unit_id ? Number(f.unit_id) : null,
      difficulty: f.difficulty || null, count: Number(f.count) }));
    if (r) { setQs(r.data); setRes({}); }
  }
  async function check(q, idx) {
    if (res[q.question_id]) return;
    const r = await run(`c${q.question_id}`, () => api.post("/student/practice/check", { question_id: q.question_id, selected_option: idx }));
    if (r) setRes({ ...res, [q.question_id]: { ...r.data, selected: idx } });
  }

  return (
    <>
      <div className="card card-pad">
        <div className="row" style={{ alignItems: "flex-end" }}>
          <Field label="Subject"><select className="input" value={f.subject_id} onChange={(e) => setF({ ...f, subject_id: e.target.value, unit_id: "" })}>
            {subjects.map((s) => <option key={s.id} value={s.id}>{s.name} ({s.code})</option>)}</select></Field>
          <Field label="Unit"><select className="input" value={f.unit_id} onChange={(e) => setF({ ...f, unit_id: e.target.value })}>
            <option value="">All units</option>{subject?.units.map((u) => <option key={u.id} value={u.id}>Unit {u.unit_no}: {u.title}</option>)}</select></Field>
          <Field label="Difficulty"><select className="input" value={f.difficulty} onChange={(e) => setF({ ...f, difficulty: e.target.value })}>
            <option value="">Any</option>{["Easy", "Medium", "Hard"].map((d) => <option key={d}>{d}</option>)}</select></Field>
          <Field label="Questions"><input className="input" type="number" min={1} max={30} style={{ width: 80 }} value={f.count} onChange={(e) => setF({ ...f, count: e.target.value })} /></Field>
          <Btn className="btn-primary" busy={busy === "start"} disabled={!f.subject_id} onClick={start}>Start drill</Btn>
        </div>
        <div className="muted small mt-s">Uses approved MCQs from the question bank – never questions from upcoming exams.</div>
      </div>
      {qs && (qs.length === 0 ? <Empty title="No bank MCQs for this selection">Try the “AI practice paper” tab – AI can make new questions for any subject.</Empty> : (
        <div className="stack mt">
          <div className="row"><b>Score: {score} / {Object.keys(res).length} answered</b><span className="muted">of {qs.length}</span></div>
          {qs.map((q, i) => {
            const r = res[q.question_id];
            return (
              <div key={q.question_id} className="card card-pad">
                <div className="row between"><b>Q{i + 1}. {q.text}</b><span className="badge">{q.difficulty}</span></div>
                {q.options.map((o) => {
                  const cls = r ? (o.index === r.correct_option ? "right" : o.index === r.selected ? "wrong" : "") : "";
                  return <div key={o.index} className={`opt ${cls}`} onClick={() => check(q, o.index)}>({"abcd"[o.index]}) {o.text}</div>;
                })}
                {r && <div className={`alert mt-s ${r.correct ? "alert-success" : "alert-warn"}`}>{r.correct ? "Correct!" : "Not quite."} {r.explanation && <>Answer: {r.explanation}</>}</div>}
              </div>
            );
          })}
        </div>
      ))}
    </>
  );
}
