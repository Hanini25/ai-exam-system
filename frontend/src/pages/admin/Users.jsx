import { useEffect, useState } from "react";
import api from "../../api/client";
import { Btn, Empty, Field, fmtDate, Loading, Modal, PageHeader, Pagination, useAction, useFetch } from "../../components/ui";

const ROLE_BADGE = { admin: "b-purple", faculty: "b-blue", reviewer: "b-amber", student: "b-green" };

/** Module 1: user and role management (admin). */
export default function Users() {
  const [role, setRole] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState(null);
  const [departments, setDepartments] = useState([]);
  const [semesters, setSemesters] = useState([]);
  const [busy, run] = useAction();
  const q = new URLSearchParams({ page, size: 20, ...(role && { role }), ...(search && { search }) });
  const { data, loading, reload } = useFetch(`/users?${q}`);

  useEffect(() => {
    api.get("/departments").then((r) => setDepartments(r.data));
    api.get("/semesters").then((r) => setSemesters(r.data)).catch(() => {});
  }, []);

  async function save() {
    const body = { ...editing, department_id: editing.department_id ? Number(editing.department_id) : null,
      semester_id: editing.role === "student" && editing.semester_id ? Number(editing.semester_id) : null };
    const ok = editing.id
      ? await run("save", () => api.put(`/users/${editing.id}`, {
        name: body.name, role: body.role, department_id: body.department_id, register_no: body.register_no || null,
        semester_id: body.semester_id, is_active: body.is_active, ...(body.new_password ? { new_password: body.new_password } : {}),
      }), "User updated")
      : await run("save", () => api.post("/users", { name: body.name, email: body.email, password: body.password,
        role: body.role, department_id: body.department_id, register_no: body.register_no || null,
        semester_id: body.semester_id }), "User created");
    if (ok) {
      setEditing(null);
      reload();
    }
  }

  return (
    <>
      <PageHeader title="Users & roles" sub="Create accounts and control who can generate, review, approve or take tests">
        <button className="btn btn-primary" onClick={() => setEditing({ role: "faculty", is_active: true, department_id: departments[0]?.id })}>
          + New user</button>
      </PageHeader>
      <div className="card">
        <div className="card-head">
          <div className="filters">
            <input className="input" placeholder="Search name, email, register no." value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }} style={{ width: 260 }} />
            <select className="input" value={role} onChange={(e) => { setRole(e.target.value); setPage(1); }}>
              <option value="">All roles</option>
              {["admin", "faculty", "reviewer", "student"].map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
          </div>
        </div>
        {loading ? <Loading /> : data?.items.length ? (
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Department</th><th>Reg. no.</th><th>Semester</th><th>Status</th><th>Created</th><th /></tr></thead>
              <tbody>
                {data.items.map((u) => (
                  <tr key={u.id}>
                    <td className="bold">{u.name}</td><td>{u.email}</td>
                    <td><span className={`badge ${ROLE_BADGE[u.role]}`}>{u.role}</span></td>
                    <td>{u.department || "-"}</td><td>{u.register_no || "-"}</td><td className="small">{u.semester || "-"}</td>
                    <td>{u.is_active ? <span className="badge b-green">Active</span> : <span className="badge b-red">Inactive</span>}</td>
                    <td className="small muted">{fmtDate(u.created_at, false)}</td>
                    <td><button className="btn btn-xs" onClick={() => setEditing({ ...u })}>Edit</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <Empty title="No users found" />}
        {data && <Pagination page={data.page} pages={data.pages} total={data.total} onPage={setPage} />}
      </div>

      {editing && (
        <Modal title={editing.id ? "Edit user" : "New user"} onClose={() => setEditing(null)}
          footer={<><button className="btn" onClick={() => setEditing(null)}>Cancel</button>
            <Btn className="btn-primary" busy={busy === "save"} onClick={save}>Save</Btn></>}>
          <div className="form-grid">
            <Field label="Full name"><input className="input" value={editing.name || ""} onChange={(e) => setEditing({ ...editing, name: e.target.value })} /></Field>
            <Field label="Email"><input className="input" type="email" disabled={!!editing.id} value={editing.email || ""}
              onChange={(e) => setEditing({ ...editing, email: e.target.value })} /></Field>
            <Field label="Role">
              <select className="input" value={editing.role} onChange={(e) => setEditing({ ...editing, role: e.target.value })}>
                <option value="admin">Admin</option><option value="faculty">Faculty</option>
                <option value="reviewer">Reviewer / HOD</option><option value="student">Student</option>
              </select>
            </Field>
            <Field label="Department">
              <select className="input" value={editing.department_id || ""} onChange={(e) => setEditing({ ...editing, department_id: e.target.value })}>
                <option value="">-</option>
                {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </Field>
            {editing.role === "student" && (
              <>
                <Field label="Register number"><input className="input" value={editing.register_no || ""}
                  onChange={(e) => setEditing({ ...editing, register_no: e.target.value })} /></Field>
                <Field label="Current semester" hint="Used for the exam timetable and seating plan">
                  <select className="input" value={editing.semester_id || ""} onChange={(e) => setEditing({ ...editing, semester_id: e.target.value })}>
                    <option value="">Not set</option>
                    {semesters.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </Field>
              </>
            )}
            {editing.id ? (
              <>
                <Field label="Reset password" hint="Leave blank to keep the current password">
                  <input className="input" type="password" value={editing.new_password || ""}
                    onChange={(e) => setEditing({ ...editing, new_password: e.target.value })} /></Field>
                <label className="check full"><input type="checkbox" checked={editing.is_active}
                  onChange={(e) => setEditing({ ...editing, is_active: e.target.checked })} /> Account active</label>
              </>
            ) : (
              <Field label="Initial password" hint="At least 8 characters">
                <input className="input" type="password" value={editing.password || ""}
                  onChange={(e) => setEditing({ ...editing, password: e.target.value })} /></Field>
            )}
          </div>
        </Modal>
      )}
    </>
  );
}
