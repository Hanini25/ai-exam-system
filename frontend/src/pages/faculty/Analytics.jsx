import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Cell, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api, { downloadFile } from "../../api/client";
import SubjectSelect, { useSelectedSubject } from "../../components/SubjectSelect";
import { Btn, Empty, Loading, PageHeader, Stat, Tabs, useAction, useFetch } from "../../components/ui";

const LEVEL_COLOR = ["#dc2626", "#f97316", "#eab308", "#16a34a"];

/** Module 12 (CO-PO attainment) + Module 14 (student performance analytics). */
export default function Analytics() {
  const [params] = useSearchParams();
  const { subjects, subjectId, setSubjectId } = useSelectedSubject();
  const [tests, setTests] = useState([]);
  const [scope, setScope] = useState(params.get("test") ? `t${params.get("test")}` : "all");
  const [tab, setTab] = useState("attainment");

  useEffect(() => {
    if (subjectId) api.get(`/tests?subject_id=${subjectId}`).then((r) => setTests(r.data.filter((t) => !t.is_practice)));
  }, [subjectId]);

  const q = scope === "all" ? `subject_id=${subjectId}` : `test_id=${scope.slice(1)}`;
  return (
    <>
      <PageHeader title="Attainment & analytics" sub="Computed only from faculty-verified marks">
        <SubjectSelect subjects={subjects} value={subjectId} onChange={(id) => { setSubjectId(id); setScope("all"); }} />
        <select className="input" style={{ width: 240 }} value={scope} onChange={(e) => setScope(e.target.value)}>
          <option value="all">All tests of this subject</option>
          {tests.map((t) => <option key={t.id} value={`t${t.id}`}>{t.title}</option>)}
        </select>
      </PageHeader>
      <Tabs value={tab} onChange={setTab} tabs={[{ key: "attainment", label: "CO–PO attainment" }, { key: "performance", label: "Student performance" }]} />
      {subjectId && (tab === "attainment" ? <Attainment q={q} /> : <Performance q={q} />)}
    </>
  );
}

function Attainment({ q }) {
  const { data, loading } = useFetch(`/analytics/attainment?${q}`);
  const [busy, run] = useAction();
  if (loading) return <Loading />;
  if (!data.students) return <Empty title="No evaluated results yet">Results appear after students submit and faculty verify marks.</Empty>;
  const [b3, b2, b1] = data.bands;
  return (
    <div className="stack">
      {data.pending_answers > 0 && <div className="alert alert-warn">{data.pending_answers} answer(s) are still awaiting faculty verification and are not included.</div>}
      <div className="grid g4">
        <Stat label="Students evaluated" value={data.students} />
        <Stat label="CO target" value={`${data.target_percent}%`} note="Score needed to attain a CO" />
        <Stat label="COs at level 3" value={data.co_rows.filter((r) => r.level === 3).length} note={`of ${data.co_rows.length}`} />
        <div className="card stat row" style={{ alignItems: "center" }}>
          <Btn className="btn-primary" busy={busy === "pdf"} onClick={async () => {
            const r = await run("pdf", () => api.post(`/analytics/attainment/export?${q}`), "Report generated");
            if (r) downloadFile(`/documents/${r.data.document_id}/download`, r.data.file_name);
          }}>⇩ Attainment report (PDF)</Btn>
        </div>
      </div>
      <div className="grid g2">
        <div className="card">
          <div className="card-head"><h3>CO attainment (% of students reaching target)</h3></div>
          <div className="card-body" style={{ height: 280 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.co_rows} margin={{ left: -18 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1e8dc" />
                <XAxis dataKey="co_code" /><YAxis domain={[0, 100]} unit="%" /><Tooltip />
                <ReferenceLine y={b3} stroke="#16a34a" strokeDasharray="4 4" label={{ value: "L3", fontSize: 11, position: "right" }} />
                <ReferenceLine y={b1} stroke="#dc2626" strokeDasharray="4 4" label={{ value: "L1", fontSize: 11, position: "right" }} />
                <Bar dataKey="attainment_percent" name="Attainment %" radius={[4, 4, 0, 0]}>
                  {data.co_rows.map((r, i) => <Cell key={i} fill={LEVEL_COLOR[r.level]} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card">
          <div className="card-head"><h3>PO attainment (0–3)</h3></div>
          <div className="card-body" style={{ height: 280 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.po_rows.map((r) => ({ ...r, value: r.attainment ?? 0 }))} margin={{ left: -18 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1e8dc" />
                <XAxis dataKey="po_code" /><YAxis domain={[0, 3]} ticks={[0, 1, 2, 3]} /><Tooltip />
                <Bar dataKey="value" name="PO attainment" fill="#c2410c" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
      <div className="card">
        <div className="card-head"><h3>Course Outcome attainment</h3>
          <span className="small muted">Level 3 ≥ {b3}% · Level 2 ≥ {b2}% · Level 1 ≥ {b1}% of students</span></div>
        <div className="table-wrap"><table className="table">
          <thead><tr><th>CO</th><th>Statement</th><th>Attempted</th><th>Attained</th><th>Attainment</th><th>Avg score</th><th>Level</th></tr></thead>
          <tbody>{data.co_rows.map((r) => (
            <tr key={r.co_code}><td className="bold">{r.co_code}</td><td className="small">{data.co_descriptions[r.co_code]}</td>
              <td>{r.students_attempted}</td><td>{r.students_attained}</td><td>{r.attainment_percent}%</td><td>{r.average_score_percent}%</td>
              <td className={r.assessed ? `lvl-${r.level}` : ""}><b>{r.assessed ? r.level : "Not assessed"}</b></td></tr>
          ))}</tbody>
        </table></div>
      </div>
      <div className="card">
        <div className="card-head"><h3>Programme Outcome attainment</h3><span className="small muted">PO = Σ(CO level × strength) ÷ Σ strength</span></div>
        <table className="table">
          <thead><tr><th>PO</th><th>Attainment</th><th>Contributing COs</th></tr></thead>
          <tbody>{data.po_rows.map((r) => (
            <tr key={r.po_code}><td className="bold">{r.po_code}</td><td>{r.attainment ?? "-"}</td><td>{r.contributing_cos.join(", ") || "-"}</td></tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  );
}

function Performance({ q }) {
  const { data, loading } = useFetch(`/analytics/performance?${q}`);
  if (loading) return <Loading />;
  if (!data.students.length) return <Empty title="No evaluated results yet" />;
  return (
    <div className="stack">
      <div className="grid g4">
        <Stat label="Class average" value={`${data.class_average}%`} />
        <Stat label="Highest" value={`${data.highest}%`} />
        <Stat label="Lowest" value={`${data.lowest}%`} />
        <Stat label="May need support" value={data.needs_support.length} note={`Below ${data.support_threshold}%`} />
      </div>
      <div className="grid g2">
        <div className="card">
          <div className="card-head"><h3>Unit-wise and CO-wise class average</h3></div>
          <div className="card-body" style={{ height: 260 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={[...data.unit_wise.map((u) => ({ name: `Unit ${u.unit_no}`, avg: u.average_percent })),
                ...data.co_wise.map((c) => ({ name: c.co_code, avg: c.average_percent }))]} margin={{ left: -18 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1e8dc" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} interval={0} /><YAxis domain={[0, 100]} /><Tooltip /><Legend />
                <Bar dataKey="avg" name="Average %" fill="#4d7c0f" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card">
          <div className="card-head"><h3>Weak topics</h3><span className="small muted">Class average below {data.weak_threshold}%</span></div>
          <div className="card-body">
            {data.weak_topics.length ? data.weak_topics.map((t, i) => (
              <div key={i} className="mb">
                <div className="row between small"><span>Unit {t.unit_no}: <b>{t.topic}</b></span><span>{t.average_percent}%</span></div>
                <div className="progress mt-s"><div style={{ width: `${t.average_percent}%`, background: "#d97706" }} /></div>
              </div>
            )) : <div className="alert alert-success">No weak topics. Every topic average is above the threshold.</div>}
          </div>
        </div>
      </div>
      <div className="card">
        <div className="card-head"><h3>Students</h3></div>
        <div className="table-wrap"><table className="table">
          <thead><tr><th>Rank</th><th>Reg. no.</th><th>Name</th><th>Score</th><th>%</th>
            {data.co_wise.map((c) => <th key={c.co_code}>{c.co_code}</th>)}<th /></tr></thead>
          <tbody>{data.students.map((s) => (
            <tr key={s.id}><td>{s.rank}</td><td>{s.register_no}</td><td className="bold">{s.name}</td><td>{s.scored}/{s.max}</td>
              <td><b>{s.percent}%</b></td>
              {data.co_wise.map((c) => <td key={c.co_code} className="small">{s.co_percent[c.co_code] ?? "-"}</td>)}
              <td>{s.needs_support && <span className="badge b-red">May need support</span>}</td></tr>
          ))}</tbody>
        </table></div>
      </div>
    </div>
  );
}
