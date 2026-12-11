import { useState } from "react";
import { Empty, fmtDate, Loading, Modal, PageHeader, StatusBadge, useFetch } from "../../components/ui";

export default function MyResults() {
  const { data, loading } = useFetch("/student/results");
  const [open, setOpen] = useState(null);
  return (
    <>
      <PageHeader title="My results" sub="Marks appear after your faculty verify them and release the results" />
      <div className="card">
        {loading ? <Loading /> : !data?.length ? <Empty title="You have not submitted any test yet" /> : (
          <table className="table">
            <thead><tr><th>Test</th><th>Subject</th><th>Submitted</th><th>Status</th><th>Marks</th><th /></tr></thead>
            <tbody>{data.map((r) => (
              <tr key={r.attempt_id}>
                <td className="bold">{r.title}{r.is_practice && <span className="badge b-purple" style={{ marginLeft: 6 }}>Practice</span>}</td>
                <td>{r.subject}</td><td className="small">{fmtDate(r.submitted_at)}</td>
                <td>{r.released ? <StatusBadge status={r.status} /> : <span className="badge">Result not released</span>}</td>
                <td className="bold">{r.total_marks != null ? `${r.total_marks} / ${r.max_marks}` : "–"}</td>
                <td><button className="btn btn-xs" onClick={() => setOpen(r.attempt_id)}>Details</button></td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </div>
      {open && <ResultDetail attemptId={open} onClose={() => setOpen(null)} />}
    </>
  );
}

function ResultDetail({ attemptId, onClose }) {
  const { data, loading } = useFetch(`/student/attempts/${attemptId}/result`);
  return (
    <Modal size="lg" title={data?.title || "Result"} onClose={onClose}>
      {loading ? <Loading /> : (
        <div className="stack">
          {!data.released && <div className="alert alert-info">Your answers are recorded. Marks will be shown when your faculty release the results.</div>}
          {data.auto_submitted && <div className="alert alert-warn">This test was submitted automatically when the time ended.</div>}
          {data.total_marks != null && <div className="alert alert-success">Total: <b>{data.total_marks} / {data.max_marks}</b></div>}
          {data.answers.map((a, i) => (
            <div key={i} className="card card-pad">
              <div className="row between"><b>Q{i + 1}. </b>
                <span className="badge">{a.final_marks != null ? `${a.final_marks} / ${a.marks}` : a.status === "pending" ? "Being evaluated" : `${a.marks} marks`}</span></div>
              <div className="pre mt-s">{a.question}</div>
              {a.type === "mcq" ? (
                <div className="small mt-s">Your answer: <b>{a.selected_option != null ? a.options[a.selected_option] : "Not answered"}</b>
                  {a.correct_option != null && <> · Correct: <b>{a.options[a.correct_option]}</b></>}</div>
              ) : <div className="small mt-s muted pre">{a.answer_text || "Not answered"}</div>}
              {a.feedback && <div className="ai-note mt-s">Feedback: {a.feedback}</div>}
              {a.remark && <div className="small mt-s">Faculty remark: {a.remark}</div>}
            </div>
          ))}
        </div>
      )}
    </Modal>
  );
}
