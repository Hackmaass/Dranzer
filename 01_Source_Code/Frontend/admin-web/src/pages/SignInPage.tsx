import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { PasswordForm } from "../components/PasswordForm";
import { api, type RoleOffer } from "../lib/api";
import { useAuth } from "../lib/auth";

function Frame({ children }: { children: ReactNode }) {
  return (
    <main className="grid min-h-dvh gap-3 p-3 max-lg:grid-rows-[auto_1fr] lg:grid-cols-2 lg:gap-4 lg:p-4">
      {/* The map from the citizens' front page: the district that this office answers to. */}
      <section className="deep relative px-6 pb-7 pt-6 lg:px-14 lg:py-12">
        <img
          src={`${import.meta.env.BASE_URL}map.webp`}
          alt=""
          className="absolute -bottom-[1%] right-6 h-[62%] w-auto max-w-none max-lg:hidden"
        />
        <div className="relative">
          <div className="flex items-center gap-3 text-3xl font-bold" lang="mr">
            <img src={`${import.meta.env.BASE_URL}logo.svg`} alt="" width={38} height={45} />
            तक्रारसाथी
          </div>
          <p className="mt-4 tall text-[2.25rem] leading-[1.1] lg:mt-10 lg:text-[clamp(3.5rem,4.6vw,6rem)]" lang="mr">
            प्रत्येक तक्रारीला उत्तर मिळते.
          </p>
        </div>
      </section>
      <section className="panel grid px-6 py-10 max-lg:justify-items-center lg:place-items-center">
        <div className="w-full max-w-sm">{children}</div>
      </section>
    </main>
  );
}

/** On a developer's computer: every role, department and taluka without a password. The live server offers nothing here. */
function RoleDoors() {
  const { openRole, loading } = useAuth();
  const [offer, setOffer] = useState<RoleOffer | null>(null);
  const [department, setDepartment] = useState("");
  const [taluka, setTaluka] = useState("");

  useEffect(() => {
    let here = true;
    api.offeredRoles().then(
      (all) => {
        if (!here) return;
        setOffer(all);
        setDepartment(all.departments[0]?.department_id ?? "");
        setTaluka(all.talukas[0] ?? "");
      },
      () => {} // 404: a real server. Only the form is shown.
    );
    return () => {
      here = false;
    };
  }, []);

  if (!offer) return null;
  return (
    <section aria-labelledby="roles-title" className="mt-10 border-t border-slate-200 pt-8">
      <h2 id="roles-title" className="text-lg font-bold">
        Open as a role
      </h2>
      <p className="mt-1 text-sm text-slate-600">Only on this computer, with made-up cases. No password is needed.</p>
      <label htmlFor="role-department" className="label mt-4">
        Department
      </label>
      <select id="role-department" className="field min-h-12" value={department} onChange={(event) => setDepartment(event.target.value)}>
        {offer.departments.map((d) => (
          <option key={d.department_id} value={d.department_id}>
            {d.department_name}
          </option>
        ))}
      </select>
      <label htmlFor="role-taluka" className="label mt-4">
        Taluka
      </label>
      <select id="role-taluka" className="field min-h-12" value={taluka} onChange={(event) => setTaluka(event.target.value)}>
        {offer.talukas.map((name) => (
          <option key={name}>{name}</option>
        ))}
      </select>
      <div className="mt-4 grid gap-2">
        {offer.roles.map(({ role, title, needs }) => (
          <button
            key={role}
            type="button"
            disabled={loading}
            className="btn min-h-12 w-full border border-slate-500 bg-white text-base"
            onClick={() => void openRole({ role, ...(needs === "department_id" ? { department_id: department } : needs === "taluka" ? { taluka } : {}) })}
          >
            {title}
          </button>
        ))}
      </div>
    </section>
  );
}

/** Every office with one made-up complaint, on a second server. Only shown where that server runs. */
function GuidedDoor() {
  const [here, setHere] = useState(false);
  useEffect(() => void api.hasGuided().then(setHere), []);
  return here ? (
    <a href="#/demo" className="btn btn-quiet mt-4 w-full">
      See how one complaint is solved
    </a>
  ) : null;
}

/** Every officer has an own login. What they see afterwards depends on their role. */
export function SignInPage() {
  const { login, loading, error } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const typed = password;
    setPassword("");
    await login(username.trim(), typed);
  };

  return (
    <Frame>
      <form onSubmit={(event) => void submit(event)}>
        <h1 className="page-title">Officer sign in</h1>
        <label htmlFor="officer-name" className="label mt-8">
          Login name
        </label>
        <input
          id="officer-name"
          autoComplete="username"
          autoCapitalize="none"
          spellCheck={false}
          required
          autoFocus
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          aria-describedby={error ? "login-error" : undefined}
          className="field min-h-12"
        />
        <label htmlFor="officer-password" className="label mt-4">
          Password
        </label>
        <input
          id="officer-password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          aria-describedby={error ? "login-error" : undefined}
          className="field min-h-12"
        />
        {error && (
          <p id="login-error" role="alert" className="mt-2 text-sm text-rose-700">
            {error}
          </p>
        )}
        <button type="submit" disabled={loading || !username.trim() || !password} className="btn btn-primary mt-6 min-h-12 w-full text-base">
          {loading ? "Signing in" : "Sign in"}
        </button>
        <p className="mt-6 text-sm text-slate-600">
          What you see depends on your role: district head, grievance officer, tahsildar, department or field worker. Forgot your password? The head of the district can give you a new one on the page “Logins”.
        </p>
      </form>
      <GuidedDoor />
      <RoleDoors />
    </Frame>
  );
}

/** After the first sign-in with a password that somebody else has seen. */
export function FirstPasswordPage({ onLater }: { onLater: () => void }) {
  const { token, officer, passwordChosen } = useAuth();
  if (!token || !officer) return null;
  return (
    <Frame>
      <h1 className="page-title">Choose your own password</h1>
      <p className="mt-2 text-sm text-slate-600">
        Welcome, {officer.full_name}. Somebody gave you this password, so please choose one that only you know.
      </p>
      <PasswordForm token={token} username={officer.username} onDone={passwordChosen} />
      <button type="button" className="btn btn-quiet mt-2 w-full" onClick={onLater}>
        Later
      </button>
    </Frame>
  );
}
