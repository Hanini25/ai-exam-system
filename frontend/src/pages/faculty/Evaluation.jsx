import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api from "../../api/client";
import SubjectSelect, { useSelectedSubject } from "../../components/SubjectSelect";
import { AI_NOTE, Btn, Empty, fmtDate, Loading, Modal, PageHeader, StatusBadge, useAction, useConfirm, useFetch } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import Icon from "../../components/Icon";

/** Module 11: AI-assisted answer evaluation with mandatory faculty verification. */
export default function Evaluation() {
  const { testId } = useParams();
  return testId ? <AttemptList testId={testId} /> : <PickTest />;
}

function PickTest() {
  const { subjects, subjectId, setSubjectId } = useSelectedSubject();
  const { data, loading } = useFetch(subjectId ? `/tests?subject_id=${subjectId}` : null);
  const nav = useNavigate();
  return (
    <>
      <PageHeader title="Evaluation" sub="Choose a test to evaluate submitted answer scripts">
        <SubjectSelect subjects={subjects} value={subjectId} onChange={setSubjectId} />
      </PageHeader>
      <div className="card">
        {loading ? <Loading /> : !data?.length ? <Empty title="No tests yet" /> : (
          <table className="table">
            <thead><tr><th>Test</th><th>Submitted</th><th>Awaiting evaluation</th><th>State</th></tr></thead>
            <tbody>{data.map((t) => (
              <tr key={t.id} className="clickable" onClick={() => nav(`/evaluation/${t.id}`)}>
                <td className="bold">{t.title}</td><td>{t.submitted}</td>
                <td>{t.pending_evaluation ? <span className="badge b-amber">{t.pending_evaluation}</span> : <span className="badge b-green">0</span>}</td>
                <td><StatusBadge status={t.state} /></td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </div>
    </>
  );
}

function AttemptList({ testId }) {
  const { data, loading, reload } = useFetch(`/tests/${testId}/attempts`);
  const [open, setOpen] = useState(null);
  if (loading) return <Loading />;
  const { test, attempts } = data;
  return (
    <>
      <PageHeader crumb={<Link to="/evaluation">Evaluation</Link>} title={test.title}
        sub={`${test.subject_code} · ${test.max_marks} marks · ${test.submitted} submitted · ${test.pending_evaluation} awaiting evaluation`}>
        <Link className="btn" to={`/analytics?test=${test.id}`}><Icon n="chart" /> Analytics</Link>
      </PageHeader>
      <div className="card">
        {!attempts.length ? <Empty title="No attempts yet" /> : (
          <table className="table">
            <thead><tr><th>Reg. no.</th><th>Student</th><th>Submitted</th><th>Status</th><th>AI suggestions</th><th>Pending</th><th>Total</th><th /></tr></thead>
            <tbody>{attempts.map((a) => (
              <tr key={a.id}>
                <td>{a.register_no}</td><td className="bold">{a.student}</td>
                <td className="small">{a.submitted_at ? fmtDate(a.submitted_at) : "-"}{a.auto_submitted && <span className="badge b-amber" style={{ marginLeft: 4 }}>auto</span>}</td>
                <td><StatusBadge status={a.status} /></td><td>{a.ai_suggested}</td><td>{a.pending || "–"}</td>
                <td className="bold">{a.status === "evaluated" ? a.total_marks : "-"}</td>
                <td><button className="btn btn-xs btn-primary" disabled={!a.submitted_at} onClick={() => setOpen(a.id)}>Evaluate</button></td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </div>
      {open && <Script attemptId={open} onClose={() => { setOpen(null); reload(); }} />}
    </>
  );
}

function Script({ attemptId, onClose }) {
  const { user } = useAuth();
  const canEdit = user.role !== "reviewer";
  const { data, setData, loading } = useFetch(`/tests/attempts/${attemptId}`);
  const [marks, setMarks] = useState({});
  const [busy, run] = useAction();
  const confirm = useConfirm();
  useEffect(() => {
    if (data) setMarks(Object.fromEntries(data.answers.map((a) => [a.id, a.final_marks ?? a.ai_suggested_marks ?? ""])));
  }, [data]);

  const updateAnswer = (ans) => setData({ ...data, answers: data.answers.map((x) => (x.id === ans.id ? ans : x)) });

  return (
    <Modal size="lg" title={data ? `${data.student} (${data.register_no}) · ${data.test_title}` : "Answer script"} onClose={onClose}
      footer={data && canEdit && <>
        <span className="small muted" style={{ marginRight: "auto" }}>Status: <StatusBadge status={data.status} /> {data.status === "evaluated" && <>Total <b>{data.total_marks}</b></>}</span>
        <Btn className="btn-ai" busy={busy === "all"} onClick={async () => {
          const r = await run("all", () => api.post(`/tests/attempts/${attemptId}/ai-suggest-all`), "AI suggestions ready. Please verify each mark.");
          if (r) setData(r.data);
        }}><Icon n="ai" /> AI suggest all</Btn>
        <Btn busy={busy === "accept"} onClick={async () => {
          if (await confirm({ title: "Accept AI marks", message: "Confirm all remaining AI-suggested marks as final? This is recorded as your decision.", confirmText: "Accept" })) {
            const r = await run("accept", () => api.post(`/tests/attempts/${attemptId}/accept-ai`), "AI marks accepted by you");
            if (r) setData(r.data);
          }
        }}>Accept remaining AI marks</Btn>
      </>}>
      {loading || !data ? <Loading /> : (
        <div className="stack">
          <div className="ai-note"><Icon n="ai" /> AI marks are suggestions only. Final marks are set only when you verify them. {AI_NOTE}</div>
          {data.answers.map((a, i) => (
            <div key={a.id} className="card">
              <div className="card-head">
                <div className="row"><b>Q{i + 1}</b><span className="badge">{a.type}</span><span className="badge">{a.marks} marks</span>
                  {a.co_code && <span className="badge b-blue">{a.co_code}</span>}</div>
                {a.verified ? <span className="badge b-green">Verified: {a.final_marks}/{a.marks}</span> : <span className="badge b-amber">Not verified</span>}
              </div>
              <div className="card-body stack">
                <div className="bold pre">{a.question}</div>
                {a.type === "mcq" ? (
                  <div>Selected: <b>{a.selected_option != null ? `(${"abcd"[a.selected_option]}) ${a.options[a.selected_option]}` : "No answer"}</b> ·
                    Correct: <b>({"abcd"[a.correct_option]}) {a.options[a.correct_option]}</b> · auto-graded</div>
                ) : (
                  <div className="grid g2">
                    <div><div className="label">Student answer</div>
                      <div className="pre" style={{ background: "var(--surface-2)", border: "1px solid var(--border)", borderRadius: 8, padding: 10, minHeight: 60 }}>
                        {a.answer_text || <span className="muted">Not answered</span>}</div></div>
                    <div><div className="label">Model answer & scheme</div>
                      <div className="small pre" style={{ padding: 10, border: "1px dashed var(--border-strong)", borderRadius: 8 }}>{a.model_answer || "No answer key"}</div>
                      {a.marking_points && <ul className="list-plain small mt-s">{a.marking_points.map((p, j) => <li key={j}>{p.point} – {p.marks}</li>)}</ul>}</div>
                  </div>
                )}
                {a.ai_justification && (
                  <div className="ai-note" style={{ display: "block" }}>
                    <b>AI suggestion: {a.ai_suggested_marks}/{a.marks}</b>
                    <table className="table small mt-s" style={{ background: "transparent" }}><tbody>
                      {a.ai_justification.points.map((p, j) => <tr key={j}><td>{p.point}</td><td className="nowrap">{p.awarded}/{p.max}</td><td className="muted">{p.reason}</td></tr>)}
                    </tbody></table>
                    {a.ai_justification.feedback && <div className="small">Feedback: {a.ai_justification.feedback}</div>}
                  </div>
                )}
                {canEdit && a.type !== "mcq" && (
                  <div className="row">
                    {!a.ai_justification && a.answer_text && (
                      <Btn className="btn-ai btn-sm" busy={busy === `ai${a.id}`} onClick={async () => {
                        const r = await run(`ai${a.id}`, () => api.post(`/tests/answers/${a.id}/ai-suggest`));
                        if (r) { updateAnswer(r.data); setMarks({ ...marks, [a.id]: r.data.ai_suggested_marks }); }
                      }}><Icon n="ai" /> AI suggest marks</Btn>
                    )}
                    <span className="label right">Final marks</span>
                    <input className="input" type="number" step="0.5" min={0} max={a.marks} style={{ width: 90 }} value={marks[a.id] ?? ""}
                      onChange={(e) => setMarks({ ...marks, [a.id]: e.target.value })} />
                    <span className="muted">/ {a.marks}</span>
                    <Btn className="btn-success btn-sm" busy={busy === `v${a.id}`} disabled={marks[a.id] === ""} onClick={async () => {
                      const r = await run(`v${a.id}`, () => api.put(`/tests/answers/${a.id}`, { final_marks: Number(marks[a.id]) }), "Marks verified");
                      if (r) setData({ ...data, status: r.data.attempt_status, total_marks: r.data.total_marks,
                        answers: data.answers.map((x) => (x.id === a.id ? r.data.answer : x)) });
                    }}>Verify</Btn>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </Modal>
  );
}
