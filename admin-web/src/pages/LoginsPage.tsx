import { useCallback, useEffect, useState, type FormEvent } from "react";
import { LoadFailed, PageSkeleton } from "../components/ui";
import { api, type Department, type NewLogin, type Officer, type OfficerLogin, type Role } from "../lib/api";
import { useDistrict } from "../lib/district";

const ROLES: Array<{ id: Role; title: string; sees: string }> = [
  { id: "district_head", title: "District head", sees: "Everything, and this page" },
  { id: "grievance_officer", title: "Grievance officer", sees: "The whole district: sorts and gives out the complaints" },
  { id: "tahsildar", title: "Tahsildar", sees: "Ordinary complaints of one taluka" },
  { id: "department_officer", title: "Department officer", sees: "Complaints of one department" },
  { id: "field_worker", title: "Field worker", sees: "Only the work that was given to this person" },
];
const NOBODY = { full_name: "", username: "", role: "department_officer" as Role, department_id: "", taluka: "" };
const needs = (role: Role) =>
  role === "tahsildar" ? "taluka" : role === "department_officer" || role === "field_worker" ? "department" : null;

interface LoginsPageProps {
  token: string;
  me: Officer;
  departments: Department[];
  notify: (text: string) => void;
}

/** The head of the district makes one login for each person. A password is shown once and is stored nowhere. */
export function LoginsPage({ token, me, departments, notify }: LoginsPageProps) {
  const district = useDistrict();
  const [logins, setLogins] = useState<OfficerLogin[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [person, setPerson] = useState(NOBODY);
  /** The login that is being changed. Null while a new one is made. */
  const [changing, setChanging] = useState<OfficerLogin | null>(null);
  const [passwords, setPasswords] = useState<Array<{ name: string; username: string; password: string }>>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setLogins(await api.getLogins(token));
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [token]);
  useEffect(() => {
    void load();
  }, [load]);

  const act = async (work: () => Promise<string>, tell: (text: string) => void = setError) => {
    setBusy(true);
    setError(null);
    try {
      notify(await work());
      await load();
    } catch (err) {
      tell(err instanceof Error ? err.message : "That did not save. Please try again.");
    } finally {
      setBusy(false);
    }
  };
  const show = (made: NewLogin[]) =>
    setPasswords((before) => [
      ...made.map(({ officer, password }) => ({ name: officer.full_name, username: officer.username, password })),
      ...before.filter((old) => !made.some(({ officer }) => officer.username === old.username)),
    ]);

  const save = (event: FormEvent) => {
    event.preventDefault();
    const limits = {
      role: person.role,
      department_id: needs(person.role) === "department" ? person.department_id || null : null,
      taluka: needs(person.role) === "taluka" ? person.taluka || null : null,
    };
    void act(async () => {
      if (changing) {
        await api.changeLogin(token, changing.officer_id, { full_name: person.full_name, ...limits });
        setChanging(null);
        setPerson(NOBODY);
        return `The login of ${person.full_name} was changed.`;
      }
      show([await api.makeLogin(token, { full_name: person.full_name, username: person.username, ...limits })]);
      setPerson(NOBODY);
      return "The login is ready. Write down the password.";
    });
  };
  const edit = (login: OfficerLogin) => {
    setChanging(login);
    setError(null);
    setPerson({
      full_name: login.full_name,
      username: login.username,
      role: login.role,
      department_id: login.department_id ?? "",
      taluka: login.taluka ?? "",
    });
    document.getElementById("login-form")?.scrollIntoView({ block: "nearest" });
  };

  if (failed && !logins) return <LoadFailed what="The logins" onRetry={() => void load()} />;
  if (!logins) return <PageSkeleton />;
  const missing = ROLES.filter((role) => !logins.some((login) => login.role === role.id));
  const limit = needs(person.role);

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="page-title">Logins</h1>
          <p className="prose-line mt-1 text-sm text-slate-600">
            One login for each person. The role decides what the person sees and may do.
          </p>
        </div>
        {missing.length > 0 && (
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={() =>
              void act(async () => {
                const made = await api.makeStarterTeam(token);
                show(made);
                return made.length ? `${made.length} logins are ready. Write down the passwords.` : "These logins exist already.";
              }, notify)
            }
          >
            Make one login for each role
          </button>
        )}
      </header>

      {passwords.length > 0 && (
        <section className="rounded-xl bg-amber-50 p-6 text-amber-900" aria-label="New passwords">
          <h2 className="font-semibold">Write these passwords down now. They are shown only once.</h2>
          <dl className="mt-3 space-y-2 text-sm">
            {passwords.map((made) => (
              <div key={made.username} className="flex flex-wrap items-center gap-x-4 gap-y-1">
                <dt className="min-w-56">
                  {made.name} · login name <strong>{made.username}</strong>
                </dt>
                <dd className="flex items-center gap-2">
                  <code className="rounded bg-white px-2 py-1 text-base text-slate-900">{made.password}</code>
                  <button
                    type="button"
                    className="btn btn-quiet"
                    onClick={() =>
                      void navigator.clipboard.writeText(made.password).then(
                        () => notify("Password copied."),
                        () => notify("Copying is not allowed here. Please write it down.")
                      )
                    }
                  >
                    Copy
                  </button>
                </dd>
              </div>
            ))}
          </dl>
          <button type="button" className="btn mt-4" onClick={() => setPasswords([])}>
            I wrote them down
          </button>
        </section>
      )}

      <div className="grid items-start gap-8 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <ul className="panel divide-y divide-slate-200" aria-label="Logins">
          {logins.map((login) => (
            <li key={login.officer_id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-3 px-6 py-4 text-sm">
              <div className="min-w-0">
                <p className="font-semibold">
                  {login.full_name}
                  {!login.active && <span className="tag ml-2 bg-slate-100 text-slate-600">Stopped</span>}
                </p>
                <p className="text-slate-600">
                  {login.role_title}
                  {(login.department_name || login.taluka) && `, ${login.department_name || login.taluka}`} · login name{" "}
                  {login.username}
                </p>
                <p className="text-xs text-slate-600">
                  {login.last_login_at
                    ? `Last signed in ${new Date(login.last_login_at).toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" })}`
                    : "Never signed in"}
                </p>
              </div>
              {login.officer_id === me.officer_id ? (
                <span className="text-slate-600">This is you</span>
              ) : (
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="btn" disabled={busy} onClick={() => edit(login)}>
                    Change
                  </button>
                  <button
                    type="button"
                    className="btn"
                    disabled={busy}
                    onClick={() =>
                      void act(async () => {
                        const { password } = await api.giveNewPassword(token, login.officer_id);
                        show([{ officer: login, password }]);
                        return "The old password does not work any more. Write down the new one.";
                      }, notify)
                    }
                  >
                    New password
                  </button>
                  <button
                    type="button"
                    className="btn"
                    disabled={busy}
                    onClick={() =>
                      void act(async () => {
                        await api.changeLogin(token, login.officer_id, { active: !login.active });
                        return login.active ? `${login.full_name} can no longer sign in.` : `${login.full_name} can sign in again.`;
                      }, notify)
                    }
                  >
                    {login.active ? "Stop" : "Start again"}
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>

        <form id="login-form" className="panel space-y-4 p-6" onSubmit={save}>
          <h2 className="section-title">{changing ? `Change ${changing.full_name}` : "New login"}</h2>
          <div>
            <label htmlFor="login-person" className="label">
              Name of the person
            </label>
            <input
              id="login-person"
              className="field"
              required
              maxLength={80}
              value={person.full_name}
              onChange={(e) => setPerson({ ...person, full_name: e.target.value })}
            />
          </div>
          {!changing && (
            <div>
              <label htmlFor="login-name" className="label">
                Login name, for example ramesh.water
              </label>
              <input
                id="login-name"
                className="field"
                required
                autoCapitalize="none"
                spellCheck={false}
                autoComplete="off"
                maxLength={40}
                value={person.username}
                onChange={(e) => setPerson({ ...person, username: e.target.value })}
              />
            </div>
          )}
          <div>
            <label htmlFor="login-role" className="label">
              Role
            </label>
            <select
              id="login-role"
              className="field"
              value={person.role}
              onChange={(e) => setPerson({ ...person, role: e.target.value as Role })}
            >
              {ROLES.map((role) => (
                <option key={role.id} value={role.id}>
                  {role.title}
                </option>
              ))}
            </select>
            <p className="mt-1 text-xs text-slate-600">Sees: {ROLES.find((role) => role.id === person.role)?.sees}</p>
          </div>
          {limit === "department" && (
            <div>
              <label htmlFor="login-department" className="label">
                Department
              </label>
              <select
                id="login-department"
                className="field"
                required
                value={person.department_id}
                onChange={(e) => setPerson({ ...person, department_id: e.target.value })}
              >
                <option value="">Choose</option>
                {departments.map((d) => (
                  <option key={d.department_id} value={d.department_id}>
                    {d.department_name}
                  </option>
                ))}
              </select>
            </div>
          )}
          {limit === "taluka" && (
            <div>
              <label htmlFor="login-taluka" className="label">
                Taluka
              </label>
              <select
                id="login-taluka"
                className="field"
                required
                value={person.taluka}
                onChange={(e) => setPerson({ ...person, taluka: e.target.value })}
              >
                <option value="">Choose</option>
                {district?.talukas.map((t) => <option key={t.name}>{t.name}</option>)}
              </select>
            </div>
          )}
          {error && (
            <p role="alert" className="text-sm text-rose-700">
              {error}
            </p>
          )}
          <button type="submit" className="btn btn-primary w-full" disabled={busy}>
            {busy ? "Saving" : changing ? "Save" : "Make the login"}
          </button>
          {changing && (
            <button
              type="button"
              className="btn w-full"
              onClick={() => {
                setChanging(null);
                setPerson(NOBODY);
              }}
            >
              Cancel
            </button>
          )}
        </form>
      </div>
    </div>
  );
}
