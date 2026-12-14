import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api, { errMsg } from "../../api/client";
import { Btn, ErrorBox, Loading, useConfirm, useToast } from "../../components/ui";
import Icon from "../../components/Icon";

const TYPE = { mcq: "MCQ", short: "Short answer", long: "Long answer", fill: "Fill in the blank" };
const pct = (a, b) => (b ? Math.round((100 * a) / b) : 0);

/** One AI practice paper: write answers (autosaved), submit, then see marks, feedback and model answers. */
export default function PracticePaper() {
  const { id } = useParams();
  const [p, setP] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    setError("");
    api.get(`/student/ai-practice/${id}`).then((r) => setP(r.data)).catch((e) => setError(errMsg(e)));
  }, [id]);
  useEffect(load, [load]);
  if (error) return <ErrorBox error={error} onRetry={load} />;
  if (!p) return <Loading text="Opening your practice paper…" />;
  return p.status === "submitted" ? <Result p={p} /> : <Attempt p={p} onDone={setP} />;
}

function Header({ p, right }) {
  return (
    <div className="card card-pad mb practice-head">
      <div className="row between">
        <div>
          <div className="muted small">Practice paper · {p.source === "AI" ? "made by AI for you" : p.source === "Previous paper" ? "previous question paper" : p.source === "Question bank" ? "from the question bank (AI was busy)" : "syllabus topic questions (AI was busy – offline mode)"}</div>
          <h2 style={{ margin: "4px 0" }}>{p.subject.name} <span className="muted" style={{ fontWeight: 500 }}>({p.subject.code})</span></h2>
          <div className="row small" style={{ gap: 8 }}>
            <span className="badge">Max marks: {p.total_marks}</span>
            <span className="badge">{p.difficulty}</span>
            <span className="badge">Suggested time: {p.time_minutes} min</span>
            {p.unit_nos?.length > 0 && <span className="badge">Units {p.unit_nos.join(", ")}</span>}
          </div>
        </div>
        {right}
      </div>
    </div>
  );
}

function Attempt({ p, onDone }) {
  const toast = useToast();
  const confirm = useConfirm();
  const [answers, setAnswers] = useState(p.saved_answers || {});
  const [hints, setHints] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [savedAt, setSavedAt] = useState(null);
  const [secs, setSecs] = useState(0);
  const dirty = useRef(false);
  const latest = useRef(answers);
  latest.current = answers;

  useEffect(() => {
    const t = setInterval(() => setSecs((s) => s + 1), 1000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    const t = setInterval(() => {
      if (!dirty.current) return;
      dirty.current = false;
      api.put(`/student/ai-practice/${p.id}/answers`, { answers: latest.current }).then(() => setSavedAt(new Date())).catch(() => { dirty.current = true; });
    }, 10000);
    return () => clearInterval(t);
  }, [p.id]);

  const set = (no, v) => { dirty.current = true; setAnswers((a) => ({ ...a, [no]: { ...a[no], ...v } })); };
  const answered = p.questions.filter((q) => {
    const a = answers[q.no];
    return a && (a.selected_option != null || (a.answer_text || "").trim());
  }).length;
  const limit = p.time_minutes * 60;
  const over = secs > limit;
  const mm = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

  async function submit() {
    const left = p.questions.length - answered;
    if (!(await confirm({ message: left ? `${left} question(s) are not answered. Submit anyway?` : "Submit your answers for checking?", confirmText: "Submit" }))) return;
    setSubmitting(true);
    try {
      const r = await api.post(`/student/ai-practice/${p.id}/submit`, { answers });
      onDone(r.data);
      window.scrollTo({ top: 0, behavior: "smooth" });
      toast.success("Checked! See your marks and feedback below.");
      if (r.data.new_badges?.length) toast.success(`New badge${r.data.new_badges.length > 1 ? "s" : ""} earned! See “Progress & badges”.`);
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setSubmitting(false);
    }
  }

  let lastSection = null;
  return (
    <>
      <Header p={p} right={
        <div className={`timer ${over ? "low" : ""}`} title="Soft timer – practice is not locked">
          ⏱ {mm(secs)}<div className="small muted">of {p.time_minutes}:00</div>
        </div>
      } />
      <div className="progress-line mb"><div style={{ width: `${pct(answered, p.questions.length)}%` }} /></div>
      <div className="stack">
        {p.questions.map((q) => {
          const head = q.section !== lastSection ? (
            <div className="pp-section" key={`s${q.section}`}>
              Section {q.section} – {TYPE[q.type] || q.type} ({q.marks} mark{q.marks > 1 ? "s" : ""} each){q.attempt_limit ? ` · answer any ${q.attempt_limit}` : ""}
            </div>
          ) : null;
          lastSection = q.section;
          const a = answers[q.no] || {};
          return (
            <div key={q.no}>
              {head}
              <div className="card card-pad">
                <div className="row between" style={{ alignItems: "flex-start" }}>
                  <b style={{ whiteSpace: "pre-wrap" }}>Q{q.no}. {q.text}</b>
                  <span className="badge" style={{ flexShrink: 0 }}>{q.marks} M{q.unit_no ? ` · U${q.unit_no}` : ""}</span>
                </div>
                {q.type === "mcq" && q.options ? (
                  <div className="stack-s mt-s">
                    {q.options.map((o, i) => (
                      <div key={i} className={`opt ${a.selected_option === i ? "selected" : ""}`} onClick={() => set(q.no, { selected_option: i })}>
                        ({"abcd"[i]}) {o}
                      </div>
                    ))}
                  </div>
                ) : (
                  <textarea className="input mt-s" rows={q.type === "long" ? 9 : 4} placeholder="Write your answer here…"
                    value={a.answer_text || ""} onChange={(e) => set(q.no, { answer_text: e.target.value })} />
                )}
                {q.hint && (hints[q.no]
                  ? <div className="alert alert-info mt-s small"><Icon n="bulb" /> <span>{q.hint}</span></div>
                  : <button className="btn btn-sm btn-ghost mt-s" onClick={() => setHints({ ...hints, [q.no]: true })}><Icon n="bulb" /> Show hint</button>)}
              </div>
            </div>
          );
        })}
      </div>
      <div className="sticky-submit">
        <span className="small muted">{answered} / {p.questions.length} answered{savedAt ? ` · saved ${savedAt.toLocaleTimeString()}` : ""}</span>
        <Btn className="btn-primary" busy={submitting} onClick={submit}>{submitting ? "AI is checking…" : "Submit & check"}</Btn>
      </div>
    </>
  );
}

function Result({ p }) {
  const nav = useNavigate();
  const score = p.score ?? 0;
  const percent = pct(score, p.total_marks);
  const grade = percent >= 90 ? "Excellent!" : percent >= 75 ? "Very good" : percent >= 50 ? "Good – keep going" : "Needs more practice";
  const weak = (p.by_unit || []).filter((u) => u.unit_no && u.max && u.got / u.max < 0.5);
  const offline = p.questions.some((q) => q.result?.offline);
  return (
    <>
      <Header p={p} right={
        <div className="score-ring" style={{ "--p": percent }}>
          <div><b>{score}</b><span>/ {p.total_marks}</span></div>
        </div>
      } />
      <div className="card card-pad mb">
        <div className="row between">
          <div>
            <h3 style={{ margin: 0 }}>{grade}</h3>
            <div className="muted">You scored {percent}%.{weak.length ? ` Revise Unit ${weak.map((u) => u.unit_no).join(", ")} again.` : " All units look good."}</div>
          </div>
          <div className="row">
            <button className="btn" onClick={() => window.print()}><Icon n="printer" /> Print</button>
            <Btn className="btn-primary" onClick={() => nav("/my/practice")}><Icon n="ai" /> New practice paper</Btn>
          </div>
        </div>
        {p.by_unit?.length > 0 && (
          <div className="unit-bars mt">
            {p.by_unit.filter((u) => u.unit_no).map((u) => (
              <div key={u.unit_no} className="unit-bar">
                <span>Unit {u.unit_no}</span>
                <div className="bar"><div style={{ width: `${pct(u.got, u.max)}%` }} className={u.got / u.max < 0.5 ? "low" : ""} /></div>
                <b>{u.got}/{u.max}</b>
              </div>
            ))}
          </div>
        )}
        {offline && <div className="alert alert-warn mt-s small">Some written answers were marked with a quick offline check because the AI was busy. Compare them with the model answers.</div>}
      </div>

      <div className="stack">
        {p.questions.map((q) => {
          const r = q.result || {};
          const a = q.answer || {};
          const full = r.awarded >= q.marks;
          return (
            <div key={q.no} className="card card-pad">
              <div className="row between" style={{ alignItems: "flex-start" }}>
                <b style={{ whiteSpace: "pre-wrap" }}>Q{q.no}. {q.text}</b>
                <span className={`badge ${full ? "b-green" : r.awarded > 0 ? "b-amber" : "b-red"}`} style={{ flexShrink: 0 }}>{r.awarded ?? 0} / {q.marks}</span>
              </div>
              {q.type === "mcq" && q.options ? (
                <div className="stack-s mt-s">
                  {q.options.map((o, i) => (
                    <div key={i} className={`opt ${i === q.correct_option ? "right" : i === a.selected_option ? "wrong" : ""}`}>
                      ({"abcd"[i]}) {o} {i === q.correct_option && "✓"}{i === a.selected_option && i !== q.correct_option && " ← your answer"}
                    </div>
                  ))}
                </div>
              ) : (
                <>
                  <div className="answer-box mt-s"><div className="small muted">Your answer</div>{a.answer_text?.trim() || <i className="muted">Not answered</i>}</div>
                  {r.points?.length > 0 && (
                    <table className="table small mt-s">
                      <tbody>{r.points.map((pt, i) => <tr key={i}><td>{pt.point}</td><td style={{ width: 70, textAlign: "right" }}><b>{pt.awarded}</b> / {pt.max}</td></tr>)}</tbody>
                    </table>
                  )}
                </>
              )}
              {r.feedback && <div className={`alert mt-s ${full ? "alert-success" : "alert-info"}`}>{r.feedback}</div>}
              {q.model_answer && (
                <details className="mt-s">
                  <summary className="link"><Icon n="bookAnswer" /> Model answer</summary>
                  <div className="answer-box model mt-s">{q.model_answer}</div>
                </details>
              )}
            </div>
          );
        })}
      </div>
      <div className="row mt"><Link className="btn" to="/my/practice">← Back to practice</Link></div>
    </>
  );
}
