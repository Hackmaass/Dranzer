import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../lib/api";

const SHORTEST = 10; // The server has the same rule.

export function PasswordForm({ token, username, onDone }: { token: string; username: string; onDone: () => void }) {
  const [old, setOld] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (password !== again) return setError("The two new passwords are not the same.");
    setBusy(true);
    setError(null);
    try {
      await api.choosePassword(token, old, password);
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not save. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  const fields = [
    { id: "old-password", label: "Old password", value: old, set: setOld, auto: "current-password" },
    { id: "new-password", label: `New password, at least ${SHORTEST} characters`, value: password, set: setPassword, auto: "new-password" },
    { id: "new-password-again", label: "New password again", value: again, set: setAgain, auto: "new-password" },
  ];
  return (
    <form className="mt-6 space-y-4" onSubmit={(event) => void submit(event)}>
      <input type="text" autoComplete="username" value={username} readOnly hidden />
      {fields.map(({ id, label, value, set, auto }) => (
        <div key={id}>
          <label htmlFor={id} className="label">
            {label}
          </label>
          <input
            id={id}
            type="password"
            autoComplete={auto}
            required
            value={value}
            onChange={(event) => set(event.target.value)}
            className="field"
          />
        </div>
      ))}
      {error && (
        <p role="alert" className="text-sm text-rose-700">
          {error}
        </p>
      )}
      <button type="submit" className="btn btn-primary w-full" disabled={busy || !old || password.length < SHORTEST || !again}>
        {busy ? "Saving" : "Save my password"}
      </button>
    </form>
  );
}

export function PasswordDialog({
  open,
  token,
  username,
  onClose,
  onDone,
}: {
  open: boolean;
  token: string;
  username: string;
  onClose: () => void;
  onDone: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (open) ref.current?.showModal();
    else ref.current?.close();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      aria-labelledby="password-title"
      className="m-auto w-[min(26rem,calc(100%-2rem))] rounded-xl p-6 backdrop:bg-brand-950/50"
    >
      <h2 id="password-title" className="section-title">
        Change my password
      </h2>
      <p className="mt-1 text-sm text-slate-600">Other computers have to sign in again.</p>
      {open && <PasswordForm token={token} username={username} onDone={onDone} />}
      <button type="button" className="btn mt-2 w-full" onClick={onClose}>
        Cancel
      </button>
    </dialog>
  );
}
