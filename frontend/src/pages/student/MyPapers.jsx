import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../../api/client";
import { Btn, Empty, ErrorBox, Loading, PageHeader, fmtDate, useAction, useFetch } from "../../components/ui";
import Icon from "../../components/Icon";

/** Question papers published (released) by faculty after the exam: view/download the PDF or
 *  write it again as a practice paper with AI marking and model answers. */
export default function MyPapers() {
  const nav = useNavigate();
  const { data, loading, error, reload } = useFetch("/student/papers");
  const [busy, run] = useAction();
  const [q, setQ] = useState("");
  const list = useMemo(() => (data || []).filter((p) =>
    `${p.exam_name} ${p.subject.name} ${p.subject.code}`.toLowerCase().includes(q.toLowerCase())), [data, q]);

  async function openPdf(p) {
    const r = await run(`pdf${p.id}`, () => api.get(`/student/papers/${p.id}/pdf`, { responseType: "blob" }));
    if (r) window.open(URL.createObjectURL(new Blob([r.data], { type: "application/pdf" })), "_blank");
  }
  async function practise(p) {
    const r = await run(`pr${p.id}`, () => api.post(`/student/papers/${p.id}/practice`));
    if (r) nav(`/my/practice/${r.data.id}`);
  }

  if (loading) return <Loading />;
  if (error) return <ErrorBox error={error} onRetry={reload} />;
  return (
    <>
      <PageHeader title="Question papers" sub="Previous papers published by your faculty. Download them, or write one again and get it checked by AI." />
      {!data.length ? (
        <Empty title="No papers published yet">Your faculty publish papers here after the exam is over. Meanwhile, try an AI practice paper in <b>Practice</b>.</Empty>
      ) : (
        <>
          <input className="input mb" placeholder="Search by subject or exam…" value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 360 }} />
          <div className="grid g3">
            {list.map((p) => (
              <div key={p.id} className="card card-pad paper-card">
                <div className="muted small">{p.subject.semester || ""} · {p.subject.code}</div>
                <h3 style={{ margin: "4px 0 2px" }}>{p.subject.name}</h3>
                <div>{p.exam_name} · Set {p.set_label}</div>
                <div className="row small muted mt-s" style={{ gap: 8 }}>
                  <span className="badge">{p.total_marks} marks</span>
                  <span className="badge">{p.questions} questions</span>
                  {p.exam_date && <span className="badge">{p.exam_date}</span>}
                </div>
                <div className="small muted mt-s">Published {fmtDate(p.approved_at, false)}</div>
                <div className="row mt">
                  <Btn className="btn-sm" busy={busy === `pdf${p.id}`} onClick={() => openPdf(p)}><Icon n="pdf" /> View PDF</Btn>
                  <Btn className="btn-sm btn-primary" busy={busy === `pr${p.id}`} onClick={() => practise(p)}><Icon n="edit" /> Write as practice</Btn>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </>
  );
}
