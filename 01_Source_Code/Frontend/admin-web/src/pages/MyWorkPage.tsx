import { useCallback, useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { AuthenticatedMediaImage } from "../components/AuthenticatedMediaImage";
import { api, type FieldCase, type Officer } from "../lib/api";
import { extensions, type MyInspection } from "../lib/extensions";

type Language = "mr" | "hi" | "en";
const KEPT = "takrarsathi_field_language";

const WORDS: Record<Language, Record<string, string>> = {
  mr: {
    title: "माझं काम", empty: "आता कुठलंही काम नाही.", failed: "काम दिसत नाही. इंटरनेट बघा.", again: "पुन्हा बघा",
    start: "काम सुरू करतो", done: "काम झालं", what: "काय केलं ते थोडक्यात लिहा", photo: "कामाचा फोटो जोडा", photoFirst: "कामाआधीचा फोटो काढा", photoReady: "फोटो जोडला. बदला",
    send: "ऑफिसला कळवा", back: "मागे", due: "शेवटची तारीख", late: "उशीर झाला आहे", urgent: "तातडीचं", order: "ऑफिसची सूचना",
    citizen: "नागरिकाने सांगितलं", waiting: "तुम्ही काम झालं असं कळवलं. आता ऑफिस तपासेल.", going: "काम सुरू आहे",
    private: "ही खाजगी तक्रार आहे. याबद्दल बाहेर कोणाशीही बोलू नका.", out: "बाहेर पडा", place: "ठिकाण", wait: "थांबा…",
    before: "नागरिकाचा फोटो", password: "पासवर्ड बदला",
    inspect: "तपासणी", times: "इतक्या वेळा बिघडलं", back2: "ऑफिसने परत पाठवलं", found: "काय आढळलं ते लिहा", inspected: "तपासणी झाली",
  },
  hi: {
    title: "मेरा काम", empty: "अभी कोई काम नहीं है।", failed: "काम नहीं दिख रहा। इंटरनेट देखिए।", again: "फिर से देखें",
    start: "काम शुरू कर रहा हूँ", done: "काम हो गया", what: "क्या किया, थोड़े में लिखिए", photo: "काम की फ़ोटो जोड़ें", photoFirst: "काम से पहले की फ़ोटो लें", photoReady: "फ़ोटो जुड़ गई। बदलें",
    send: "दफ़्तर को बताएँ", back: "पीछे", due: "आख़िरी तारीख", late: "देर हो गई है", urgent: "ज़रूरी", order: "दफ़्तर की सूचना",
    citizen: "नागरिक ने बताया", waiting: "आपने बताया कि काम हो गया। अब दफ़्तर जाँच करेगा।", going: "काम चल रहा है",
    private: "यह निजी शिकायत है। इसके बारे में बाहर किसी से बात न करें।", out: "बाहर निकलें", place: "जगह", wait: "रुकिए…",
    before: "नागरिक की फ़ोटो", password: "पासवर्ड बदलें",
    inspect: "जाँच", times: "इतनी बार ख़राब हुआ", back2: "दफ़्तर ने वापस भेजा", found: "क्या मिला, लिखिए", inspected: "जाँच हो गई",
  },
  en: {
    title: "My work", empty: "There is no work for you now.", failed: "Your work could not be loaded. Check the internet.", again: "Try again",
    start: "I am starting", done: "The work is done", what: "Write shortly what you did", photo: "Add a photo of the work", photoFirst: "Take a photo before the work", photoReady: "Photo added. Change it",
    send: "Tell the office", back: "Back", due: "Last day", late: "This is late", urgent: "Urgent", order: "Order from the office",
    citizen: "The citizen said", waiting: "You said that the work is done. The office checks it now.", going: "Work has started",
    private: "This is a private complaint. Do not talk about it with anybody outside.", out: "Log out", place: "Place", wait: "Please wait…",
    before: "Photo from the citizen", password: "Change my password",
    inspect: "Inspection", times: "Times it broke", back2: "Sent back by the office", found: "Write what you found", inspected: "The inspection is done",
  },
};

interface MyWorkPageProps {
  token: string;
  officer: Officer;
  onSignOut: () => void;
  onChangePassword?: () => void;
}

/** Everything a field worker needs, at phone size: what, where, until when, and two buttons. */
export function MyWorkPage({ token, officer, onSignOut, onChangePassword }: MyWorkPageProps) {
  const [language, setLanguage] = useState<Language>(() => {
    const kept = localStorage.getItem(KEPT);
    return kept === "hi" || kept === "en" ? kept : "mr";
  });
  const [cases, setCases] = useState<FieldCase[] | null>(null);
  const [inspections, setInspections] = useState<MyInspection[]>([]);
  const [failed, setFailed] = useState(false);
  const words = WORDS[language];

  const load = useCallback(async () => {
    try {
      const [work, checks] = await Promise.all([api.getMyWork(token, language), extensions.myInspections(token, language).catch(() => [])]);
      setCases(work);
      setInspections(checks);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [token, language]);

  // New work appears without a tap: when the page is looked at again, and every half minute.
  useEffect(() => {
    void load();
    const look = () => document.visibilityState === "visible" && void load();
    const timer = setInterval(look, 30_000);
    document.addEventListener("visibilitychange", look);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", look);
    };
  }, [load]);

  const changed = (updated: FieldCase) =>
    setCases((all) => all?.map((c) => (c.grievance_id === updated.grievance_id ? updated : c)) ?? all);

  return (
    <div className="mx-auto min-h-dvh max-w-2xl sm:py-6" lang={language}>
      <header className="on-plate sticky top-3 z-10 mx-3 mt-3 flex items-center gap-3 rounded-3xl bg-plate py-3 pl-4 pr-3 text-white shadow-(--shadow-float)">
        <img src={`${import.meta.env.BASE_URL}logo.svg`} alt="" width={32} height={38} />
        <div className="min-w-0 flex-1">
          <p className="truncate font-bold">{officer.full_name}</p>
        </div>
        <select
          aria-label="भाषा / Language"
          className="field w-auto rounded-full"
          value={language}
          onChange={(event) => {
            localStorage.setItem(KEPT, event.target.value);
            setLanguage(event.target.value as Language);
          }}
        >
          <option value="mr">मराठी</option>
          <option value="hi">हिन्दी</option>
          <option value="en">English</option>
        </select>
      </header>

      <main className="space-y-4 px-3 py-6">
        <h1 className="page-title">{words.title}</h1>
        {failed && (
          <div role="alert" className="rounded-lg bg-amber-50 p-4 text-amber-900">
            <p>{words.failed}</p>
            <button type="button" className="btn mt-3" onClick={() => void load()}>
              {words.again}
            </button>
          </div>
        )}
        {!cases && !failed && <div role="status" className="skeleton h-48 rounded-xl" />}
        {cases?.length === 0 && inspections.length === 0 && <p className="panel px-6 py-10 text-2xl font-bold">{words.empty}</p>}
        {inspections.map((work) => (
          <InspectionWork key={work.number} token={token} work={work} language={language} onChanged={load} />
        ))}
        {cases?.map((c) => (
          <Work key={c.grievance_id} token={token} work={c} language={language} onChanged={changed} />
        ))}
      </main>

      <footer className="flex justify-between gap-3 px-4 pb-8">
        {onChangePassword && (
          <button type="button" className="btn btn-quiet" onClick={onChangePassword}>
            {words.password}
          </button>
        )}
        <button type="button" className="btn btn-quiet" onClick={onSignOut}>
          {words.out}
        </button>
      </footer>
    </div>
  );
}

function Work({
  token,
  work,
  language,
  onChanged,
}: {
  token: string;
  work: FieldCase;
  language: Language;
  onChanged: (updated: FieldCase) => void;
}) {
  const words = WORDS[language];
  const [reporting, setReporting] = useState(false);
  const [note, setNote] = useState("");
  const [photo, setPhoto] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const act = async (what: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await what();
    } catch (err) {
      setError(err instanceof Error ? err.message : words.failed);
    } finally {
      setBusy(false);
    }
  };
  const addPhoto = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) void act(async () => setPhoto((await api.uploadMedia(token, file, false)).attachment_id));
  };
  const addPhotoBefore = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file)
      void act(async () => onChanged(await api.addMyBeforePhoto(token, work.grievance_id, language, (await api.uploadMedia(token, file, false)).attachment_id)));
  };
  const report = (event: FormEvent) => {
    event.preventDefault();
    void act(async () => {
      onChanged(
        await api.finishMyWork(token, work.grievance_id, language, {
          note: note.trim(),
          ...(photo ? { after_attachment_id: photo } : {}),
        })
      );
      setReporting(false);
    });
  };

  return (
    <article className="panel overflow-hidden" aria-label={work.service}>
      <div className="space-y-3 p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h2 className="tall text-[2.25rem] leading-[1.1]">{work.service}</h2>
          <span className="text-xs text-slate-600">{work.grievance_id}</span>
        </div>
        <p className="flex flex-wrap gap-2 empty:hidden">
          {work.late && <span className="tag bg-rose-600 text-white">{words.late}</span>}
          {work.urgent && <span className="tag bg-amber-400 text-slate-900">{words.urgent}</span>}
          {work.state === "started" && <span className="tag bg-slate-800 text-white">{words.going}</span>}
        </p>
        <dl className="divide-y divide-slate-200 text-base">
          <Line name={words.place} value={[work.place, work.taluka].filter(Boolean).join(", ")} />
          <Line name={words.due} value={work.due} />
          {work.instruction && <Line name={words.order} value={work.instruction} />}
          {work.words && <Line name={words.citizen} value={work.words} />}
        </dl>
        {work.private && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{words.private}</p>}
        {work.photo && (
          <AuthenticatedMediaImage
            token={token}
            grievanceId={work.grievance_id}
            kind="before"
            alt={words.before}
            className="max-h-64 w-full rounded-lg object-cover"
          />
        )}
      </div>

      <div className="space-y-3 border-t border-slate-200 p-4">
        {work.state === "done" ? (
          <>
            <p className="rounded-lg bg-emerald-600 p-3 font-semibold text-white">{words.waiting}</p>
            {work.note && <p>{work.note}</p>}
          </>
        ) : reporting ? (
          <form className="space-y-3" onSubmit={report}>
            <label className="label" htmlFor={`note-${work.grievance_id}`}>
              {words.what}
            </label>
            <textarea
              id={`note-${work.grievance_id}`}
              className="field text-base"
              rows={3}
              required
              minLength={3}
              autoFocus
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
            {!work.private && (
              <label className="btn relative w-full focus-within:outline-2 focus-within:outline-brand-600">
                {photo ? words.photoReady : words.photo}
                <input type="file" accept="image/*" className="absolute inset-0 opacity-0" onChange={addPhoto} />
              </label>
            )}
            <button type="submit" className="btn btn-primary min-h-12 w-full text-base" disabled={busy || note.trim().length < 3}>
              {busy ? words.wait : words.send}
            </button>
            <button type="button" className="btn w-full" disabled={busy} onClick={() => setReporting(false)}>
              {words.back}
            </button>
          </form>
        ) : (
          <>
            {!work.photo && !work.private && (
              <label className="btn relative w-full focus-within:outline-2 focus-within:outline-brand-600">
                {busy ? words.wait : words.photoFirst}
                <input type="file" accept="image/*" className="absolute inset-0 opacity-0" disabled={busy} onChange={addPhotoBefore} />
              </label>
            )}
            {work.state === "given" && (
              <button
                type="button"
                className="btn btn-primary min-h-12 w-full text-base"
                disabled={busy}
                onClick={() => void act(async () => onChanged(await api.startMyWork(token, work.grievance_id, language)))}
              >
                {busy ? words.wait : words.start}
              </button>
            )}
            <button
              type="button"
              className={`btn min-h-12 w-full text-base ${work.state === "started" ? "btn-primary" : ""}`}
              disabled={busy}
              onClick={() => setReporting(true)}
            >
              {words.done}
            </button>
          </>
        )}
        {error && (
          <p role="alert" className="text-sm text-rose-700">
            {error}
          </p>
        )}
      </div>
    </article>
  );
}

/** An agreed inspection of a place that keeps breaking. No complaint of a citizen stands in it. */
function InspectionWork({ token, work, language, onChanged }: { token: string; work: MyInspection; language: Language; onChanged: () => Promise<void> }) {
  const words = WORDS[language];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const move = async (note?: string) => {
    setBusy(true);
    setError("");
    try {
      await extensions.moveInspection(token, work.number, language, note);
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : words.failed);
    }
    setBusy(false);
  };
  return (
    <article className="panel overflow-hidden" aria-label={`${words.inspect}, ${work.service}`}>
      <div className="space-y-3 p-4">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <h2 className="tall text-[2.25rem] leading-[1.1]">{words.inspect}: {work.service}</h2>
          <span className="text-xs text-slate-600">{work.number}</span>
        </div>
        <p className="flex flex-wrap gap-2 empty:hidden">
          {work.late && <span className="tag bg-rose-600 text-white">{words.late}</span>}
          {work.state === "started" && <span className="tag bg-slate-800 text-white">{words.going}</span>}
        </p>
        <dl className="divide-y divide-slate-200 text-base">
          <Line name={words.place} value={[work.place, work.taluka].filter(Boolean).join(", ")} />
          <Line name={words.due} value={work.due} />
          <Line name={words.times} value={String(work.times)} />
          <Line name={words.order} value={work.instruction} />
          {work.returned && <Line name={words.back2} value={work.returned} />}
        </dl>
      </div>
      <div className="space-y-3 border-t border-slate-200 p-4">
        {work.state === "submitted" ? (
          <p className="rounded-lg bg-emerald-600 p-3 font-semibold text-white">{words.waiting}</p>
        ) : work.state === "started" ? (
          <form
            className="space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              void move(String(new FormData(event.currentTarget).get("note")).trim());
            }}
          >
            <label className="block">
              <span className="label">{words.found}</span>
              <textarea name="note" className="field text-base" rows={3} required minLength={3} maxLength={1000} />
            </label>
            <button type="submit" className="btn btn-primary min-h-12 w-full text-base" disabled={busy}>{busy ? words.wait : words.inspected}</button>
          </form>
        ) : (
          <button type="button" className="btn btn-primary min-h-12 w-full text-base" disabled={busy} onClick={() => void move()}>{busy ? words.wait : words.start}</button>
        )}
        {error && <p role="alert" className="text-sm text-rose-700">{error}</p>}
      </div>
    </article>
  );
}

function Line({ name, value }: { name: string; value: string }) {
  return (
    <div className="grid grid-cols-[7rem_minmax(0,1fr)] gap-x-4 py-2.5">
      <dt className="text-sm text-slate-600">{name}</dt>
      <dd className="whitespace-pre-wrap font-medium break-words">{value}</dd>
    </div>
  );
}
