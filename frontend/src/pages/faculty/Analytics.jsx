import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import api, { downloadFile } from "../../api/client";
import SubjectSelect, { useSelectedSubject } from "../../components/SubjectSelect";
import { ChartCard, ColumnChart, Legend, useVizTheme } from "../../components/charts";
import { Btn, Empty, Loading, PageHeader, Stat, Tabs, useAction, useFetch } from "../../components/ui";
import Icon from "../../components/Icon";

const levelColor = (level, t) => [t.vizRamp0, t.vizRamp1, t.vizRamp2, t.vizRamp3][level] || t.vizRamp0;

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
          }}><Icon n="download" /> Attainment report (PDF)</Btn>
        </div>
      </div>
      <div className="grid g2">
        <ChartCard title="CO attainment" icon="target" tone="blue" sub={`% of students scoring at least ${data.target_percent}% in each CO · bar shade = attainment level`} height={260}
          table={{ columns: ["CO", "Attainment", "Level"], rows: data.co_rows.map((r) => [r.co_code, `${r.attainment_percent}%`, r.assessed ? r.level : "Not assessed"]) }}>
          <ColumnChart data={data.co_rows} x="co_code" y="attainment_percent" name="Attainment" unit="%" domain={[0, 100]}
            ticks={[0, 25, 50, 75, 100]} colorOf={(r, t) => levelColor(r.level, t)}
            refs={[{ value: b3, label: "Level 3", unit: "%" }, { value: b1, label: "Level 1", unit: "%" }]} />
        </ChartCard>
        <ChartCard title="PO attainment" icon="certificate" tone="orange" sub="Scale 0–3, through the CO–PO matrix" height={260}
          table={{ columns: ["PO", "Attainment (0–3)"], rows: data.po_rows.map((r) => [r.po_code, r.attainment ?? "–"]) }}>
          <ColumnChart data={data.po_rows.map((r) => ({ ...r, value: r.attainment ?? 0 }))} x="po_code" y="value" name="Attainment"
            domain={[0, 3]} ticks={[0, 1, 2, 3]} valueLabels />
        </ChartCard>
      </div>
      <LevelKey bands={data.bands} />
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

function LevelKey({ bands }) {
  const t = useVizTheme();
  const [b3, b2, b1] = bands;
  return (
    <Legend items={[{ label: `Level 0 · below ${b1}%`, color: t.vizRamp0 }, { label: `Level 1 · ${b1}%+`, color: t.vizRamp1 },
      { label: `Level 2 · ${b2}%+`, color: t.vizRamp2 }, { label: `Level 3 · ${b3}%+`, color: t.vizRamp3 }]} />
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
        <div className="stack">
          <ChartCard title="Class average by unit" icon="books" tone="teal" height={200}
            table={{ columns: ["Unit", "Average %"], rows: data.unit_wise.map((u) => [`Unit ${u.unit_no}`, `${u.average_percent}%`]) }}>
            <ColumnChart data={data.unit_wise.map((u) => ({ name: `Unit ${u.unit_no}`, avg: u.average_percent }))} x="name" y="avg"
              name="Class average" unit="%" domain={[0, 100]} ticks={[0, 50, 100]} refs={[{ value: data.weak_threshold, label: "Weak", unit: "%" }]} />
          </ChartCard>
          <ChartCard title="Class average by Course Outcome" icon="ranking" tone="amber" height={200}
            table={{ columns: ["CO", "Average %"], rows: data.co_wise.map((c) => [c.co_code, `${c.average_percent}%`]) }}>
            <ColumnChart data={data.co_wise.map((c) => ({ name: c.co_code, avg: c.average_percent }))} x="name" y="avg"
              name="Class average" unit="%" domain={[0, 100]} ticks={[0, 50, 100]} />
          </ChartCard>
        </div>
        <div className="card">
          <div className="card-head"><h3>Weak topics</h3><span className="small muted">Class average below {data.weak_threshold}%</span></div>
          <div className="card-body">
            {data.weak_topics.length ? data.weak_topics.map((t, i) => (
              <div key={i} className="mb">
                <div className="row between small"><span>Unit {t.unit_no}: <b>{t.topic}</b></span><span>{t.average_percent}%</span></div>
                <div className="meter mt-s"><div style={{ width: `${t.average_percent}%`, background: "var(--viz-warning)" }} /></div>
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
