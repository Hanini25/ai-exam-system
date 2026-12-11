import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "../../api/client";
import SimpleCrud from "../../components/SimpleCrud";
import { PageHeader, Tabs } from "../../components/ui";

/** Module 2: Institutional academic configuration. */
export default function Academic() {
  const [tab, setTab] = useState("subjects");
  const [refs, setRefs] = useState({ departments: [], programmes: [], semesters: [] });
  const [programmeId, setProgrammeId] = useState(null);

  const loadRefs = () =>
    Promise.all([api.get("/departments"), api.get("/programmes"), api.get("/semesters")]).then(([d, p, s]) => {
      setRefs({ departments: d.data, programmes: p.data, semesters: s.data });
      setProgrammeId((cur) => cur || p.data[0]?.id || null);
    });
  useEffect(() => {
    loadRefs();
  }, []);

  const opt = (list, label = (x) => x.name) => list.map((x) => ({ value: x.id, label: label(x) }));

  return (
    <>
      <PageHeader title="Academic configuration" sub="Departments, diploma programmes, semesters, subjects and Programme Outcomes" />
      <Tabs value={tab} onChange={setTab} tabs={[
        { key: "subjects", label: "Subjects" }, { key: "departments", label: "Departments" },
        { key: "programmes", label: "Programmes" }, { key: "semesters", label: "Semesters" },
        { key: "pos", label: "Programme Outcomes (POs)" }]} />

      {tab === "departments" && (
        <SimpleCrud title="Departments" listUrl="/departments" itemUrl={(id) => `/departments/${id}`} onChanged={loadRefs}
          columns={[{ key: "code", label: "Code" }, { key: "name", label: "Name" }]}
          fields={[{ key: "code", label: "Code" }, { key: "name", label: "Department name" }]} />
      )}
      {tab === "programmes" && (
        <SimpleCrud title="Programmes" listUrl="/programmes" itemUrl={(id) => `/programmes/${id}`} onChanged={loadRefs}
          columns={[{ key: "code", label: "Code" }, { key: "name", label: "Name" }, { key: "department", label: "Department" }]}
          fields={[{ key: "code", label: "Code" }, { key: "name", label: "Programme name" },
            { key: "department_id", label: "Department", type: "select-number", options: opt(refs.departments), full: true }]} />
      )}
      {tab === "semesters" && (
        <SimpleCrud title="Semesters" listUrl="/semesters" itemUrl={(id) => `/semesters/${id}`} onChanged={loadRefs} canDelete
          columns={[{ key: "number", label: "No." }, { key: "name", label: "Name" }]}
          fields={[{ key: "number", label: "Number", type: "number" }, { key: "name", label: "Name (e.g. Semester III)" }]} />
      )}
      {tab === "subjects" && (
        <SimpleCrud title="Subjects" listUrl="/subjects" itemUrl={(id) => `/subjects/${id}`}
          columns={[{ key: "code", label: "Code", render: (s) => <Link to={`/subjects/${s.id}`}>{s.code}</Link> },
            { key: "name", label: "Name" }, { key: "semester", label: "Semester" }, { key: "programme", label: "Programme" },
            { key: "credits", label: "Credits" },
            { key: "units", label: "Units / COs / Qs", render: (s) => `${s.unit_count} / ${s.co_count} / ${s.question_count ?? "-"}` }]}
          fields={[{ key: "code", label: "Subject code" }, { key: "name", label: "Subject name" },
            { key: "semester_id", label: "Semester", type: "select-number", options: opt(refs.semesters) },
            { key: "credits", label: "Credits", type: "number", default: 3 },
            { key: "department_id", label: "Department", type: "select-number", options: opt(refs.departments) },
            { key: "programme_id", label: "Programme", type: "select-number", options: opt(refs.programmes) }]} />
      )}
      {tab === "pos" && (
        <div className="stack">
          <div className="row">
            <span className="label">Programme</span>
            <select className="input" style={{ width: 320 }} value={programmeId || ""} onChange={(e) => setProgrammeId(Number(e.target.value))}>
              {refs.programmes.map((p) => <option key={p.id} value={p.id}>{p.code} – {p.name}</option>)}
            </select>
          </div>
          {programmeId && (
            <SimpleCrud key={programmeId} title="Programme Outcomes" listUrl={`/programmes/${programmeId}/pos`}
              itemUrl={(id) => `/pos/${id}`}
              columns={[{ key: "po_code", label: "Code" }, { key: "description", label: "Description" }]}
              fields={[{ key: "po_code", label: "Code (PO1 / PSO1)" },
                { key: "description", label: "Description", type: "textarea", full: true }]} />
          )}
          <p className="muted small">Course Outcomes and the CO–PO matrix are set per subject under <Link to="/subjects">Subjects & syllabus</Link>.</p>
        </div>
      )}
    </>
  );
}
