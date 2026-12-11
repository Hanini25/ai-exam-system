import { useEffect, useState } from "react";
import api from "../api/client";

const ROMAN = { I: 1, II: 2, III: 3, IV: 4, V: 5, VI: 6, VII: 7, VIII: 8 };
const semNo = (s) => ROMAN[(s.semester || "").replace("Semester ", "")] || 99;
/** Sort subjects by semester, then by name. */
export const sortSubjects = (list) => [...list].sort((a, b) => semNo(a) - semNo(b) || a.name.localeCompare(b.name));

/** Subject dropdown that remembers the last chosen subject across pages. */
export function useSubjects() {
  const [subjects, setSubjects] = useState([]);
  useEffect(() => {
    api.get("/subjects").then((r) => setSubjects(sortSubjects(r.data))).catch(() => setSubjects([]));
  }, []);
  return subjects;
}

export function useSelectedSubject() {
  const subjects = useSubjects();
  const [subjectId, setSubjectIdState] = useState(() => Number(localStorage.getItem("aes_subjectId")) || null);
  useEffect(() => {
    if (subjects.length && !subjects.find((s) => s.id === subjectId)) setSubjectIdState(subjects[0].id);
  }, [subjects, subjectId]);
  const setSubjectId = (id) => {
    localStorage.setItem("aes_subjectId", id);
    setSubjectIdState(Number(id));
  };
  return { subjects, subjectId, setSubjectId, subject: subjects.find((s) => s.id === subjectId) };
}

export default function SubjectSelect({ subjects, value, onChange, style }) {
  return (
    <select className="input" style={{ width: 280, ...style }} value={value || ""} onChange={(e) => onChange(Number(e.target.value))}>
      {!subjects.length && <option value="">No subjects</option>}
      {subjects.map((s) => (
        <option key={s.id} value={s.id}>{s.semester ? `Sem ${s.semester.replace("Semester ", "")} · ` : ""}{s.name} ({s.code})</option>
      ))}
    </select>
  );
}
