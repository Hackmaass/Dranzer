import type { AdminTab } from "../lib/pages";

interface CommandGuidePageProps {
  categoriesCount: number;
  departmentsCount: number;
  onNavigateTab: (tab: AdminTab) => void;
}

const STEPS: Array<{ title: string; text: string; tab: AdminTab; link: string }> = [
  {
    title: "Start with the most urgent complaint",
    text: "The dashboard lists complaints by danger first, then by time left.",
    tab: "overview",
    link: "Open the dashboard",
  },
  {
    title: "Check the category and assign it",
    text: "Read what the citizen said. Correct the category if the AI got it wrong, then assign the complaint.",
    tab: "queue",
    link: "Open complaints",
  },
  {
    title: "Group reports of the same problem",
    text: "One team can fix several reports together. No complaint is ever deleted or merged by itself.",
    tab: "duplicates",
    link: "Open similar reports",
  },
  {
    title: "Act before the deadline",
    text: "Delays shows what is late and what is likely to be late.",
    tab: "sla",
    link: "Open delays",
  },
  {
    title: "Upload proof when the work is done",
    text: "The citizen then confirms the repair. If it is not fixed, the complaint opens again.",
    tab: "audit",
    link: "Open the decision log",
  },
];

const RULES: Array<[string, string]> = [
  [
    "Sensitive complaints always wait for a person",
    "Women's safety, child safety, live wires, public threats and confidential medical complaints are never closed automatically.",
  ],
  [
    "AI suggests, rules decide",
    "The AI reads the complaint. Fixed district rules choose the department and decide whether an officer must look first.",
  ],
  [
    "Identities stay hidden",
    "For protected complaints, the map shows only the taluka, photo location data is removed, and no calls or messages are sent out.",
  ],
  [
    "Citizens have the last word",
    "Nothing is sent until the citizen confirms it, and they can reopen a complaint that was not really fixed.",
  ],
  [
    "Everybody sees only their own work",
    "The head of the district makes one login for each person. A Tahsildar sees one taluka, a department officer one department, and a field worker only the work given to them.",
  ],
  [
    "Opened is not sent",
    "Gmail and WhatsApp open with a ready message, and you press Send there. The dashboard never says “sent” when it cannot know it.",
  ],
  ["Every decision is recorded", "The decision log shows who did what and when, and reveals later changes to any entry."],
];

export function CommandGuidePage({ categoriesCount, departmentsCount, onNavigateTab }: CommandGuidePageProps) {
  return (
    <div className="space-y-8">
      <header className="room">
        <h1 className="page-title">How this works</h1>
        <p className="mt-1 text-sm text-slate-600">Five steps from a new complaint to a confirmed repair.</p>
      </header>

      <div className="grid items-start gap-x-14 gap-y-10 xl:grid-cols-[minmax(0,1fr)_28rem]">
      <ol className="divide-y divide-slate-200 border-y border-slate-200">
        {STEPS.map((step, i) => (
          <li key={step.title} className="flex gap-5 py-6">
            <span className="w-8 shrink-0 text-[2rem] font-bold leading-8 tabular-nums text-brand-600">
              {i + 1}
            </span>
            <div>
              <h2 className="text-lg font-bold">{step.title}</h2>
              <p className="mt-1 text-sm text-slate-700">{step.text}</p>
              <button type="button" className="btn btn-quiet -ml-2 mt-1" onClick={() => onNavigateTab(step.tab)}>
                {step.link}
              </button>
            </div>
          </li>
        ))}
      </ol>

      <div className="space-y-9 rounded-lg bg-ground p-8">
      <section>
        <h2 className="section-title">Rules the system always follows</h2>
        <dl className="mt-4 space-y-5">
          {RULES.map(([title, text]) => (
            <div key={title}>
              <dt className="font-semibold">{title}</dt>
              <dd className="prose-line mt-1 text-sm text-slate-700">{text}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section>
        <h2 className="section-title">Where the rules come from</h2>
        <p className="mt-2 text-sm text-slate-700">
          The district&apos;s own records: {categoriesCount} complaint categories, {departmentsCount} departments and
          800 past complaints.
        </p>
        <button type="button" className="btn mt-4" onClick={() => onNavigateTab("history")}>
          See past cases and policies
        </button>
      </section>
      </div>
      </div>
    </div>
  );
}
