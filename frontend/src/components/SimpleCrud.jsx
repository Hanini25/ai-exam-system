import { useState } from "react";
import api from "../api/client";
import { Btn, Empty, ErrorBox, Field, Loading, Modal, useAction, useConfirm, useFetch } from "./ui";

/**
 * Generic list + add/edit/delete card used by the admin configuration screens.
 * fields: [{ key, label, type: "text"|"number"|"select"|"textarea", options: [{value,label}], full }]
 */
export default function SimpleCrud({ title, listUrl, createUrl, itemUrl, columns, fields, empty, canEdit = true,
  canDelete = true, onChanged }) {
  const { data, loading, error, reload } = useFetch(listUrl);
  const [editing, setEditing] = useState(null);
  const [busy, run] = useAction();
  const confirm = useConfirm();

  async function save() {
    const body = { ...editing };
    delete body.id;
    fields.forEach((f) => {
      if (f.type === "number" || f.type === "select-number") body[f.key] = body[f.key] === "" || body[f.key] == null ? null : Number(body[f.key]);
    });
    const ok = await run("save", () => (editing.id ? api.put(itemUrl(editing.id), body) : api.post(createUrl || listUrl, body)),
      "Saved");
    if (ok) {
      setEditing(null);
      reload();
      onChanged?.();
    }
  }

  async function remove(row) {
    if (!(await confirm({ title: "Delete", message: `Delete "${row.name || row.code || row.po_code || row.co_code}"?`, danger: true, confirmText: "Delete" }))) return;
    if (await run("del", () => api.delete(itemUrl(row.id)), "Deleted")) {
      reload();
      onChanged?.();
    }
  }

  const blank = Object.fromEntries(fields.map((f) => [f.key, f.default ?? ""]));
  return (
    <div className="card">
      <div className="card-head">
        <h3>{title}</h3>
        {canEdit && <button className="btn btn-primary btn-sm" onClick={() => setEditing(blank)}>+ Add</button>}
      </div>
      {loading ? <Loading /> : error ? <div className="card-body"><ErrorBox error={error} onRetry={reload} /></div> : (
        data?.length ? (
          <div className="table-wrap">
            <table className="table">
              <thead><tr>{columns.map((c) => <th key={c.key}>{c.label}</th>)}{canEdit && <th />}</tr></thead>
              <tbody>
                {data.map((row) => (
                  <tr key={row.id}>
                    {columns.map((c) => <td key={c.key}>{c.render ? c.render(row) : row[c.key]}</td>)}
                    {canEdit && (
                      <td className="nowrap" style={{ textAlign: "right" }}>
                        <button className="btn btn-xs" onClick={() => setEditing({ ...row })}>Edit</button>{" "}
                        {canDelete && <button className="btn btn-xs btn-danger" onClick={() => remove(row)}>Delete</button>}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : <Empty title={empty || "No records yet"} />
      )}
      {editing && (
        <Modal title={`${editing.id ? "Edit" : "Add"} ${title.replace(/s$/, "").toLowerCase()}`} onClose={() => setEditing(null)}
          footer={<><button className="btn" onClick={() => setEditing(null)}>Cancel</button>
            <Btn className="btn-primary" busy={busy === "save"} onClick={save}>Save</Btn></>}>
          <div className="form-grid">
            {fields.map((f) => (
              <Field key={f.key} label={f.label} hint={f.hint} className={f.full ? "full" : ""}>
                {f.type === "select" || f.type === "select-number" ? (
                  <select className="input" value={editing[f.key] ?? ""} onChange={(e) => setEditing({ ...editing, [f.key]: e.target.value })}>
                    <option value="">Select…</option>
                    {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                  </select>
                ) : f.type === "textarea" ? (
                  <textarea className="input" value={editing[f.key] ?? ""} onChange={(e) => setEditing({ ...editing, [f.key]: e.target.value })} />
                ) : (
                  <input className="input" type={f.type === "number" ? "number" : "text"} value={editing[f.key] ?? ""}
                    onChange={(e) => setEditing({ ...editing, [f.key]: e.target.value })} />
                )}
              </Field>
            ))}
          </div>
        </Modal>
      )}
    </div>
  );
}
