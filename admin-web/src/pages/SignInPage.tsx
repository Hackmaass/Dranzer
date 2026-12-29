import { useState, type FormEvent, type ReactNode } from "react";
import { PasswordForm } from "../components/PasswordForm";
import { useAuth } from "../lib/auth";

function Frame({ children }: { children: ReactNode }) {
  return (
    <main className="grid min-h-dvh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      {/* The stone at night from the citizens' front page: the promise that this office keeps. */}
      <section className="relative overflow-hidden bg-[#05060d] px-6 py-6 text-white max-lg:min-h-72 max-lg:bg-[url(/night.webp)] max-lg:bg-cover max-lg:bg-[62%_40%] lg:px-12 lg:py-10">
        <img
          src="/night-tall.webp"
          alt=""
          className="absolute bottom-0 right-0 h-[82%] w-auto max-w-none [mask-composite:intersect] [mask-image:linear-gradient(90deg,transparent,#000_20%),linear-gradient(transparent,#000_30%)] max-lg:hidden"
        />
        <div className="relative">
          <img src="/word.svg" alt="Takrarsathi" width={140} height={46} className="h-11 w-auto lg:h-14" />
          <p className="mt-8 max-w-[7ch] font-display text-[1.625rem] leading-[1.4] lg:mt-10 lg:max-w-[12ch] lg:text-[3rem]" lang="mr">
            प्रत्येक तक्रारीला उत्तर मिळते.
          </p>
        </div>
      </section>
      <section className="grid place-items-center px-6 py-8">
        <div className="w-full max-w-sm">{children}</div>
      </section>
    </main>
  );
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
          className="field"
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
          className="field"
        />
        {error && (
          <p id="login-error" role="alert" className="mt-2 text-sm text-rose-700">
            {error}
          </p>
        )}
        <button type="submit" disabled={loading || !username.trim() || !password} className="btn btn-primary mt-6 w-full">
          {loading ? "Signing in" : "Sign in"}
        </button>
        <p className="mt-6 text-sm text-slate-600">
          Forgot your password? The head of the district can give you a new one on the page “Logins”.
        </p>
      </form>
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
