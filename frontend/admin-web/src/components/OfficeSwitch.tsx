import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { api, type Offices, type Role } from "../lib/api";
import { useAuth } from "../lib/auth";

/** While the head of the district looks at the page of another officer, a line above it says whose page it is. */
export function OpenedOffice({ onChange, children }: { onChange: () => void; children: ReactNode }) {
  const { officer, head, openOffice } = useAuth();
  if (!head || !officer) return children;
  return (
    <div className="switched">
      <nav className="switch" aria-label="Whose page this is">
        <p className="min-w-0 truncate">
          <span className="max-sm:sr-only">You see the page of: </span>
          <strong className="font-semibold">{officer.full_name}</strong>
        </p>
        <button type="button" className="btn" onClick={onChange}>Change officer</button>
        <button type="button" className="btn btn-quiet" onClick={() => void openOffice(null)}>
          <span><span className="max-sm:hidden">Back to </span>District head</span>
        </button>
      </nav>
      {children}
    </div>
  );
}

/** Every officer and every department, without another password. Only the server decides who may do this. */
export function OfficeDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open) ref.current?.showModal();
    else ref.current?.close();
  }, [open]);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby="office-title" className="m-auto w-[min(28rem,calc(100%-2rem))] rounded-xl p-6 backdrop:bg-brand-950/50">
      <h2 id="office-title" className="section-title">Change officer</h2>
      <p className="mt-1 text-sm text-slate-600">You see and do what this officer can. The decision log also keeps your name.</p>
      {open && <OfficeForm onDone={onClose} />}
      <button type="button" className="btn mt-2 w-full" onClick={onClose}>Cancel</button>
    </dialog>
  );
}

function OfficeForm({ onDone }: { onDone: () => void }) {
  const { token, officer, head, openOffice } = useAuth();
  const mine = head?.token ?? token;
  const [offices, setOffices] = useState<Offices | null>(null);
  const [role, setRole] = useState<Role>(head && officer ? officer.role : "department_officer");
  const [department, setDepartment] = useState(officer?.role === "department_officer" ? officer.department_id ?? "" : "");
  const [taluka, setTaluka] = useState(officer?.taluka ?? "");
  const [worker, setWorker] = useState(officer?.role === "field_worker" ? officer.officer_id : "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!mine) return;
    let active = true;
    api.offices(mine).then(
      (found) => {
        if (!active) return;
        setOffices(found);
        setDepartment((before) => before || found.departments[0]?.department_id || "");
        setTaluka((before) => before || found.talukas[0] || "");
        setWorker((before) => before || found.field_workers[0]?.officer_id || "");
      },
      () => active && setError("The list of officers could not be loaded. Close this and try again.")
    );
    return () => {
      active = false;
    };
  }, [mine]);

  if (!offices) return <p className="mt-4 text-sm" role={error ? "alert" : "status"}>{error ?? "Loading"}</p>;
  const nameOf = (id: string | null) => offices.departments.find((d) => d.department_id === id)?.department_name;
  const nobody = role === "field_worker" && !offices.field_workers.length;

  const save = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const place = { department_officer: department, tahsildar: taluka, field_worker: worker, grievance_officer: "", district_head: "" }[role];
    const opened = await openOffice(role === "district_head" ? null : { role, place });
    setBusy(false);
    if (opened) onDone();
    else setError("This page could not be opened. Please try again.");
  };

  return (
    <form className="mt-4 space-y-4" onSubmit={save}>
      <label className="block">
        <span className="font-semibold">Officer</span>
        <select className="field mt-1 w-full" value={role} onChange={(event) => setRole(event.target.value as Role)}>
          {offices.roles.map((r) => <option key={r.role} value={r.role}>{r.title}</option>)}
        </select>
      </label>
      {role === "department_officer" && (
        <label className="block">
          <span className="font-semibold">Department</span>
          <select className="field mt-1 w-full" value={department} onChange={(event) => setDepartment(event.target.value)}>
            {offices.departments.map((d) => <option key={d.department_id} value={d.department_id}>{d.department_name}</option>)}
          </select>
        </label>
      )}
      {role === "tahsildar" && (
        <label className="block">
          <span className="font-semibold">Taluka</span>
          <select className="field mt-1 w-full" value={taluka} onChange={(event) => setTaluka(event.target.value)}>
            {offices.talukas.map((name) => <option key={name}>{name}</option>)}
          </select>
        </label>
      )}
      {role === "field_worker" && !nobody && (
        <label className="block">
          <span className="font-semibold">Person</span>
          <select className="field mt-1 w-full" value={worker} onChange={(event) => setWorker(event.target.value)}>
            {offices.field_workers.map((w) => (
              <option key={w.officer_id} value={w.officer_id}>
                {w.full_name}{nameOf(w.department_id) && !w.full_name.includes(nameOf(w.department_id)!) ? `, ${nameOf(w.department_id)}` : ""}
              </option>
            ))}
          </select>
        </label>
      )}
      {nobody && <p className="text-sm">There is no field worker yet. Make one on the page “Logins”.</p>}
      {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
      <button type="submit" className="btn btn-primary w-full" disabled={busy || nobody}>{busy ? "Opening" : "Open this page"}</button>
    </form>
  );
}
