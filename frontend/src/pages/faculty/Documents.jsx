import { Link } from "react-router-dom";
import api, { downloadFile } from "../../api/client";
import { Empty, fmtDate, Loading, PageHeader, useAction, useConfirm, useFetch } from "../../components/ui";
import { useAuth } from "../../context/AuthContext";
import Icon from "../../components/Icon";

const KIND = { paper: "Question paper", answer_key: "Answer key", copo_report: "CO–PO report", attainment: "Attainment report" };

/** Module 9: secure examination document management (role-restricted, every download logged). */
export default function Documents() {
  const { user } = useAuth();
  const { data, loading, reload } = useFetch("/documents");
  const [, run] = useAction();
  const confirm = useConfirm();
  return (
    <>
      <PageHeader title="Secure documents" sub="Files are stored outside the web folder and served only to authorised users. Every download is logged." />
      <div className="card">
        {loading ? <Loading /> : !data?.length ? <Empty title="No exported documents yet">Approve a paper and export it from its Export tab.</Empty> : (
          <div className="table-wrap"><table className="table">
            <thead><tr><th>Document</th><th>Type</th><th>Paper</th><th>Format</th><th>Created by</th><th>Created</th><th /></tr></thead>
            <tbody>{data.map((d) => (
              <tr key={d.id}>
                <td className="bold small">{d.file_name}</td>
                <td><span className={`badge ${d.kind === "answer_key" ? "b-red" : "b-blue"}`}>{KIND[d.kind] || d.kind}</span></td>
                <td className="small">{d.paper_id ? <Link to={`/papers/${d.paper_id}`}>{d.subject_code} · {d.exam_name} · Set {d.set_label} (v{d.paper_version})</Link> : "-"}</td>
                <td>{d.fmt.toUpperCase()}</td><td className="small">{d.created_by}</td><td className="small muted">{fmtDate(d.created_at)}</td>
                <td className="nowrap">
                  <button className="btn btn-xs" onClick={() => run("dl", () => downloadFile(`/documents/${d.id}/download`, d.file_name))}><Icon n="download" /> Download</button>{" "}
                  {user.role === "admin" && <button className="btn btn-xs btn-danger" onClick={async () => {
                    if (await confirm({ message: `Delete ${d.file_name}?`, danger: true })) if (await run("d", () => api.delete(`/documents/${d.id}`), "Deleted")) reload();
                  }}>Delete</button>}
                </td>
              </tr>
            ))}</tbody>
          </table></div>
        )}
      </div>
    </>
  );
}
