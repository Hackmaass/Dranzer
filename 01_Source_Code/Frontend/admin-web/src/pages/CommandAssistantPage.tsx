import { ArrowUpRight, Send } from "lucide-react";
import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { TAB_TITLES, type AdminTab } from "../lib/pages";
import { api, type Category, type Department, type Grievance } from "../lib/api";


interface CommandAssistantPageProps {
  token: string;
  queue: Grievance[];
  categories: Category[];
  departments: Department[];
  onOpenTicketId: (grievanceId: string) => void;
  onNavigateTab: (tab: AdminTab) => void;
}

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  referencedIds?: string[];
  suggestedTab?: string | null;
}

const STARTER_PROMPTS = [
  "Which complaints were sent automatically, and why?",
  "Which department and taluka need attention right now?",
  "Which complaints are waiting for my decision?",
  "How are women's safety complaints protected?",
];

export function CommandAssistantPage({
  token,
  queue,
  categories,
  departments,
  onOpenTicketId,
  onNavigateTab,
}: CommandAssistantPageProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const sendMessage = async (text: string) => {
    const clean = text.trim();
    if (!clean || busy) return;

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      content: clean,
    };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setError(null);
    setBusy(true);

    try {
      const res = await api.askAssistant(token, {
        question: clean,
        history: messages.slice(-8).map((m) => ({ role: m.role, content: m.content })),
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: res.answer,
          referencedIds: res.referenced_grievance_ids,
          suggestedTab: res.suggested_tab,
        },
      ]);
      setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }), 60);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to reach assistant");
    } finally {
      setBusy(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendMessage(input);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void sendMessage(input);
    }
  };

  const questions = (
    <ul className="mt-1 divide-y divide-brand-800/20 border-b border-brand-800/20">
      {STARTER_PROMPTS.map((q) => (
        <li key={q}>
          <button type="button" disabled={busy} onClick={() => void sendMessage(q)} className="flex min-h-12 w-full items-center py-2.5 text-left font-medium hover:underline hover:underline-offset-4">
            {q}
          </button>
        </li>
      ))}
    </ul>
  );
  const fresh = messages.length === 0;

  return (
    <div className="talk" data-new={fresh || undefined}>
      <header className="talk-side">
        <h1 className="page-title">Ask the assistant</h1>
        <p className="mt-2 text-sm text-slate-600">
          Answers come from the live complaints and past cases. Check the case before acting on them.
        </p>
        <h2 className="mt-8 text-base font-bold">You can ask, for example</h2>
        {questions}
        {messages.length > 0 && (
          <button
            type="button"
            className="btn mt-6"
            onClick={() => {
              setMessages([]);
              setError(null);
            }}
          >
            New chat
          </button>
        )}
      </header>
      <section className="flex min-h-0 flex-col max-xl:min-h-[60vh]">
        <div role="log" aria-label="Answers" className="mx-auto w-full max-w-3xl flex-1 space-y-4 overflow-y-auto px-4 py-8">
          {fresh ? (
            <div className="grid min-h-full content-center text-base">
              <h1 className="board-title">What do you want to know about the district?</h1>
              <p className="mt-3 text-slate-600">Answers come from the live complaints and past cases. Check the case before acting on them.</p>
              <h2 className="mt-8 font-bold">You can ask, for example</h2>
              {questions}
            </div>
          ) : (
            <div className="space-y-3.5">
              {messages.map((m) =>
                m.role === "user" ? (
                  <div key={m.id} className="flex justify-end">
                    <div className="max-w-[78%] px-4 py-2.5 rounded-3xl rounded-br-md bg-plate text-white text-sm leading-relaxed">
                      {m.content}
                    </div>
                  </div>
                ) : (
                  <div key={m.id} className="flex justify-start">
                    <div className="max-w-[88%] rounded-3xl rounded-bl-md bg-brand-100 px-4 py-3 space-y-2.5">
                      <div className="text-sm text-slate-900 whitespace-pre-wrap leading-relaxed">
                        {m.content}
                      </div>

                      {((m.referencedIds && m.referencedIds.length > 0) || m.suggestedTab) && (
                        <div className="pt-2 border-t border-brand-200/80 flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            {(m.referencedIds || []).map((id) => (
                              <button
                                key={id}
                                type="button"
                                onClick={() => onOpenTicketId(id)}
                                className="btn"
                              >
                                {id}
                              </button>
                            ))}
                          </div>
                          {m.suggestedTab && TAB_TITLES[m.suggestedTab as AdminTab] && (
                            <button
                              type="button"
                              onClick={() => onNavigateTab(m.suggestedTab as AdminTab)}
                              className="btn btn-quiet"
                            >
                              <span>{TAB_TITLES[m.suggestedTab as AdminTab]}</span>
                              <ArrowUpRight className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                )
              )}

              {busy && (
                <div className="flex justify-start">
                  <div className="px-4 py-2.5 rounded-xl border border-brand-200 bg-brand-50/40 text-xs font-medium text-brand-900">
                    Checking the records…
                  </div>
                </div>
              )}

              {error && (
                <div role="alert" className="p-3 rounded-xl border border-rose-300 bg-rose-50 text-xs font-medium text-rose-900">
                  {error}
                </div>
              )}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="mx-auto w-full max-w-3xl shrink-0 px-4 pb-6 pt-2">
          <div className="flex items-center gap-2 border border-slate-400 rounded-3xl pl-4 pr-1.5 py-1.5 bg-white has-[textarea:focus-visible]:outline-2 has-[textarea:focus-visible]:outline-offset-2 has-[textarea:focus-visible]:outline-brand-600">
            <textarea
              aria-label="Your question"
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask about complaints or delays"
              className="flex-1 resize-none bg-transparent min-h-11 py-2.5 text-sm text-slate-900 focus:outline-none"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              className="btn btn-primary shrink-0"
              aria-label="Send message"
            >
              <Send className="w-4 h-4" aria-hidden="true" />
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
