import { Link } from "react-router-dom";
import { sortSubjects } from "../../components/SubjectSelect";
import { Empty, Loading, PageHeader, useFetch } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";

export default function Subjects() {
  const { user } = useAuth();
  const { data, loading } = useFetch("/subjects");
  return (
    <>
      <PageHeader title="Subjects & syllabus" sub="Units, topics, Course Outcomes, CO–PO matrix and syllabus documents">
        {user.role === "admin" && <Link className="btn" to="/admin/academic">Manage subjects</Link>}
      </PageHeader>
      {loading ? <Loading /> : !data?.length ? <Empty title="No subjects in your department" /> : (
        <div className="grid g3">
          {sortSubjects(data).map((s) => (
            <Link key={s.id} to={`/subjects/${s.id}`} className="card card-pad" style={{ color: "inherit", textDecoration: "none" }}>
              <div className="row between"><span className="badge b-blue">{s.code}</span><span className="small muted">{s.semester}</span></div>
              <h3 className="mt-s">{s.name}</h3>
              <div className="small muted mt-s">{s.programme}</div>
              <div className="row mt small" style={{ gap: 16 }}>
                <span><b>{s.unit_count}</b> units</span><span><b>{s.co_count}</b> COs</span><span><b>{s.question_count}</b> questions</span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </>
  );
}
