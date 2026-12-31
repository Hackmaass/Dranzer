import { CheckCircle2, Lock, PhoneCall, Search, Send, ShieldCheck, Volume2 } from "lucide-react";
import { Segments } from "../components/Segments";
import { useCallback, useEffect, useMemo, useState } from "react";
import { LoadFailed } from "../components/ui";
import { api, type Category, type Department, type Grievance, type OutreachStatusResponse, type VoicePreviewResponse } from "../lib/api";
import { formatChannel, formatDelivery, formatStatusBadge, isLate } from "../lib/plainEnglish";

interface OutreachHubPageProps {
  token: string;
  queue: Grievance[];
  categories: Category[];
  departments: Department[];
  onOpenTicketId: (grievanceId: string) => void;
}

type Channel = "voice_call" | "sms";
type QueueFilter = "all" | "resolved" | "at_risk" | "sensitive";

export function OutreachHubPage({
  token,
  queue,
  categories,
  departments,
  onOpenTicketId,
}: OutreachHubPageProps) {
  const [statusFailed, setStatusFailed] = useState(false);
  const [previewFailed, setPreviewFailed] = useState(false);
  const [previewAttempt, setPreviewAttempt] = useState(0);
  const [statusData, setStatusData] = useState<OutreachStatusResponse | null>(null);
  const [filter, setFilter] = useState<QueueFilter>("all");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string>("");
  const [voicePreview, setVoicePreview] = useState<VoicePreviewResponse | null>(null);
  const [customNote, setCustomNote] = useState("");
  const [channels, setChannels] = useState<Channel[]>(["voice_call"]);
  const [language, setLanguage] = useState<"en" | "hi" | "mr">("en");
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [audioBusy, setAudioBusy] = useState(false);
  const [dispatchBusy, setDispatchBusy] = useState(false);
  const [bulkBusy, setBulkBusy] = useState(false);
  const [banner, setBanner] = useState<string | null>(null);

  const catMap = useMemo(
    () => new Map(categories.map((c) => [c.category_id, c])),
    [categories]
  );
  const deptMap = useMemo(
    () => new Map(departments.map((d) => [d.department_id, d])),
    [departments]
  );

  const loadOutreachStatus = useCallback(async () => {
    try {
      setStatusData(await api.getOutreachStatus(token));
      setStatusFailed(false);
    } catch {
      setStatusFailed(true);
    }
  }, [token]);

  useEffect(() => {
    void loadOutreachStatus();
  }, [loadOutreachStatus]);

  const filteredQueue = useMemo(() => {
    const q = search.trim().toLowerCase();
    return queue.filter((g) => {
      if (filter === "resolved" && !["Resolved", "Auto-Resolved"].includes(g.status)) return false;
      if (filter === "at_risk" && !isLate(g)) return false;
      if (filter === "sensitive" && !g.sensitive && !g.identity_hiding) return false;
      if (!q) return true;
      return (
        g.grievance_id.toLowerCase().includes(q) ||
        g.ai_summary.toLowerCase().includes(q) ||
        g.broad_location_taluka.toLowerCase().includes(q)
      );
    });
  }, [queue, filter, search]);

  useEffect(() => {
    if (!selectedId && filteredQueue.length > 0) {
      setSelectedId(filteredQueue[0].grievance_id);
    }
  }, [filteredQueue, selectedId]);

  useEffect(() => {
    let active = true;
    const loadPreview = async () => {
      if (!selectedId) {
        setVoicePreview(null);
        return;
      }
      try {
        const res = await api.getVoicePreview(token, selectedId, customNote);
        if (!active) return;
        setVoicePreview(res);
        setPreviewFailed(false);
      } catch {
        if (!active) return;
        setVoicePreview(null);
        setPreviewFailed(true);
      }
    };
    // Wait for a pause in typing instead of asking the server for every letter.
    const timer = setTimeout(() => void loadPreview(), 300);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [token, selectedId, customNote, previewAttempt]);

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  const toggleChannel = (ch: Channel) => {
    setChannels((prev) =>
      prev.includes(ch) ? prev.filter((item) => item !== ch) : [...prev, ch]
    );
  };

  const handlePlayVoiceAgent = async () => {
    if (!voicePreview) return;
    setAudioBusy(true);
    setBanner(null);
    try {
      const blob = await api.synthesizeVoiceAudio(token, {
        text: voicePreview.call_script,
        language,
      });
      if (audioUrl) URL.revokeObjectURL(audioUrl);
      setAudioUrl(URL.createObjectURL(blob));
    } catch (err) {
      setBanner(err instanceof Error ? err.message : "Could not generate audio preview");
    } finally {
      setAudioBusy(false);
    }
  };

  const handleDispatchSelected = async () => {
    if (!selectedId || channels.length === 0) return;
    setDispatchBusy(true);
    setBanner(null);
    try {
      const res = await api.sendCitizenOutreach(token, selectedId, {
        channels,
        custom_message: customNote.trim() || undefined,
      });
      if (res.already_sent) {
        setBanner(`${selectedId}: this update was already sent a moment ago.`);
        return;
      }
      const summary = res.dispatched.map((d) => `${formatChannel(d.channel, d.message_body)}: ${formatDelivery(d.status).toLowerCase()}`).join(", ");
      setBanner(`${selectedId}: ${summary}.`);
      await loadOutreachStatus();
    } catch (err) {
      setBanner(err instanceof Error ? err.message : "Outreach failed");
    } finally {
      setDispatchBusy(false);
    }
  };

  const handleBulkOverdueReminder = async () => {
    const targets = queue
      .filter(
        (g) =>
          isLate(g) &&
          !g.sensitive &&
          !g.identity_hiding
      )
      .slice(0, 8);
    if (targets.length === 0) {
      setBanner("No delayed complaints can be messaged right now.");
      return;
    }
    setBulkBusy(true);
    setBanner(null);
    let sent = 0;
    try {
      for (const t of targets) {
        await api.sendCitizenOutreach(token, t.grievance_id, {
          channels: ["sms"],
        });
        sent += 1;
      }
      setBanner(
        `Updates prepared for ${sent} delayed complaints. Protected complaints were skipped.`
      );
      await loadOutreachStatus();
    } catch (err) {
      setBanner(
        `Stopped after ${sent} of ${targets.length} complaints. ${err instanceof Error ? err.message : "Please try again."}`
      );
      await loadOutreachStatus();
    } finally {
      setBulkBusy(false);
    }
  };

  const selectedTicket = queue.find((g) => g.grievance_id === selectedId) || null;
  const isProtected = Boolean(voicePreview?.protected_mode);

  return (
    <div className="space-y-6 text-sm text-slate-900">
      {/* Header & Channel Readiness Strip */}
      <section className="space-y-4">
        <div className="room flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="page-title">Calls and messages</h1>
            <p className="prose-line mt-1 text-sm text-slate-600">
              Tell citizens what is happening with their complaint. Protected complaints are never
              called or messaged, because phones are often shared.
            </p>
          </div>

          <button
            type="button"
            disabled={bulkBusy}
            onClick={() => void handleBulkOverdueReminder()}
            className="btn btn-primary shrink-0"
          >
            {bulkBusy ? "Sending…" : "Update citizens about delays"}
          </button>
        </div>

        {statusData && !statusData.twilio_configured && (
          <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-900">
            Test mode: SMS and calls are not connected, so they are recorded here but not sent.
          </p>
        )}

        {banner && (
          <div role="status" className="p-3.5 rounded-xl border border-brand-300 bg-brand-50 text-sm font-medium text-brand-950 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-brand-700 shrink-0" />
            <span>{banner}</span>
          </div>
        )}
      </section>

      {/* Main Split: Select Case + Calling Agent Studio */}
      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[22rem_minmax(0,1fr)]">
        {/* Left: Case Selector List */}
        <section className="panel p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-950">Complaints ({filteredQueue.length})</h2>
          </div>

          <div className="relative">
            <Search className="w-4 h-4 text-slate-600 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="search"
              aria-label="Search complaints"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search complaints"
              className="field pl-9"
            />
          </div>

          <Segments>
            {(
              [
                { id: "all", label: "All" },
                { id: "resolved", label: "Fixed" },
                { id: "at_risk", label: "Delayed" },
                { id: "sensitive", label: "Protected" },
              ] as const
            ).map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => setFilter(f.id)}
                className="choice"
                aria-pressed={filter === f.id}
              >
                {f.label}
              </button>
            ))}
          </Segments>

          <div className="-mx-4 max-h-[31rem] xl:max-h-[calc(100dvh-24rem)] divide-y divide-slate-200 overflow-y-auto border-y border-slate-200">
            {filteredQueue.length === 0 ? (
              <div className="p-4 text-sm text-slate-600">
                No complaints match.
              </div>
            ) : (
              filteredQueue.map((g) => {
                const active = g.grievance_id === selectedId;
                const cat = catMap.get(g.category_id);
                const badge = formatStatusBadge(g.status);
                return (
                  <button
                    key={g.grievance_id}
                    type="button"
                    onClick={() => {
                      setSelectedId(g.grievance_id);
                      setAudioUrl(null);
                    }}
                    className="case-row block space-y-1 px-4"
                    aria-current={active}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="whitespace-nowrap text-xs font-semibold text-brand-950">
                        {g.grievance_id}
                      </span>
                      <span className={`tag ${badge.className}`}>
                        {badge.label}
                      </span>
                    </div>
                    <div className="text-xs font-semibold text-slate-950 truncate">
                      {cat?.subcategory || g.category_id}
                    </div>
                    <div className="text-xs text-slate-700 truncate">
                      {g.broad_location_taluka}: {g.ai_summary}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </section>

        <div className="min-w-0 space-y-6">
        {/* Right: Autonomous Calling Agent & Dispatch Controls */}
        <section className="panel p-5 space-y-5">
          {previewFailed && selectedTicket ? (
            <LoadFailed what="The message" onRetry={() => setPreviewAttempt((n) => n + 1)} />
          ) : !selectedTicket || !voicePreview ? (
            <div className="p-8 text-center text-sm text-slate-700">
              Choose a complaint to see the message.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-brand-100 pb-3.5">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-semibold text-slate-950">
                      {catMap.get(selectedTicket.category_id)?.subcategory || selectedTicket.category_id}
                    </h2>
                    <span className="whitespace-nowrap text-xs font-semibold text-brand-900 bg-brand-50 border border-brand-200 px-2 py-0.5 rounded">
                      {selectedTicket.grievance_id}
                    </span>
                  </div>
                  <div className="text-xs text-slate-700 mt-1">
                    Department:{" "}
                    {deptMap.get(selectedTicket.department_id)?.department_name ||
                      selectedTicket.department_id}{" "}
                    <span className="ml-3">Contact:</span>{" "}
                    <span className="font-semibold text-slate-950">
                      {isProtected
                        ? "Kept private"
                        : voicePreview.masked_phone || "No checked phone number"}
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => onOpenTicketId(selectedTicket.grievance_id)}
                  className="btn"
                >
                  Open complaint
                </button>
              </div>

              {isProtected ? (
                <div className="p-4 rounded-xl bg-amber-50 text-sm text-amber-900 space-y-2">
                  <div className="font-semibold text-sm flex items-center gap-2">
                    <Lock className="w-4 h-4 text-amber-800 shrink-0" />
                    <span>Calls and messages are turned off</span>
                  </div>
                  <p className="leading-relaxed">
                    This person asked to stay anonymous, or the complaint is sensitive. They can see
                    updates privately in the citizen app.
                  </p>
                </div>
              ) : (
                <>
                  {/* Spoken Script Box + Play Audio */}
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="text-xs font-semibold text-brand-900">
                        What the citizen will hear
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <select
                          aria-label="Voice preview language"
                          value={language}
                          onChange={(e) => setLanguage(e.target.value as "en" | "hi" | "mr")}
                          className="field"
                        >
                          <option value="en">English</option>
                          <option value="hi">Hindi</option>
                          <option value="mr">Marathi</option>
                        </select>
                        <button
                          type="button"
                          disabled={audioBusy}
                          onClick={() => void handlePlayVoiceAgent()}
                          className="btn btn-primary"
                        >
                          <Volume2 className="w-3.5 h-3.5" />
                          <span>{audioBusy ? "Preparing…" : "Listen"}</span>
                        </button>
                      </div>
                    </div>

                    <div className="prose-line rounded-lg bg-brand-50 p-4 text-base leading-relaxed">
                      &ldquo;{voicePreview.call_script}&rdquo;
                    </div>

                    {audioUrl && (
                      <div className="pt-1">
                        <audio controls autoPlay src={audioUrl} className="w-full h-10" />
                      </div>
                    )}

                    <div className="flex items-center gap-2 text-xs text-slate-700">
                      <ShieldCheck className="w-4 h-4 text-brand-700 shrink-0" />
                      <span>
                        On the call, the citizen presses <strong>1</strong> if it is fixed or{" "}
                        <strong>2</strong> to reopen the complaint.
                      </span>
                    </div>
                  </div>

                  {/* Channel Picker + Custom Note + Send */}
                  <div className="space-y-3">
                    <div className="text-xs font-semibold text-brand-800">
                      Send by
                    </div>
                    <div className="flex flex-wrap gap-2.5">
                      {(
                        [
                          { id: "voice_call", label: "Phone call", icon: PhoneCall },
                          { id: "sms", label: "SMS", icon: Send },
                        ] as const
                      ).map(({ id, label, icon: Icon }) => {
                        const active = channels.includes(id);
                        return (
                          <button
                            key={id}
                            type="button"
                            onClick={() => toggleChannel(id)}
                            className="choice"
                            aria-pressed={active}
                          >
                            <Icon className="w-4 h-4" />
                            <span>{label}</span>
                          </button>
                        );
                      })}
                    </div>

                    <input
                      type="text"
                      aria-label="Note for the citizen (optional)"
                      value={customNote}
                      onChange={(e) => setCustomNote(e.target.value)}
                      placeholder="Add a note (optional)"
                      className="field"
                    />

                    <button
                      type="button"
                      disabled={dispatchBusy || channels.length === 0}
                      onClick={() => void handleDispatchSelected()}
                      className="btn btn-primary"
                    >
                      {dispatchBusy
                        ? "Sending…"
                        : "Send update"}
                    </button>
                  </div>
                </>
              )}
            </>
          )}
        </section>
      {/* District Call & Message Receipts Ledger */}
      <section className="panel p-5 space-y-3">
        <h2 className="text-base font-semibold text-slate-950">
          Recent calls and messages
        </h2>
        {statusFailed && !statusData ? (
          <LoadFailed what="Recent messages" onRetry={() => void loadOutreachStatus()} />
        ) : !statusData || statusData.recent_notifications.length === 0 ? (
          <div className="text-sm text-slate-600">
            Nothing has been sent yet.
          </div>
        ) : (
          <ul className="@container -mx-5 divide-y divide-slate-200 border-t border-slate-200">
            {statusData.recent_notifications.slice(0, 20).map((n) => (
              <li key={n.id} className="record">
                <div>
                  <button type="button" onClick={() => onOpenTicketId(n.grievance_id)} className="record-link">
                    {n.grievance_id}
                  </button>
                </div>
                <p className="prose-line">{n.message_body}</p>
                <div className="text-xs text-slate-600">
                  <span className="block text-sm font-semibold text-slate-900">{formatDelivery(n.status)}</span>
                  {formatChannel(n.channel, n.message_body)}, {n.recipient_masked.replace("protected-in-app", "private")}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>
        </div>
      </div>
    </div>
  );
}
