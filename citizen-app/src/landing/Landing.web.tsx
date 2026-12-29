import { MARK, WORD, WORD_BOX } from "./logo";
import React, { useEffect, useRef, useState } from "react";
import { Image } from "react-native";
import type { CategoryItem } from "../api/client";
import { departmentName, districtName, PROBLEMS, type AppLanguage, type ProblemName } from "../i18n/translations";
import { LANDING, LIMITS, type Part } from "./copy";
import { useWorld, type Answer, type Wish } from "./useWorld.web";
import "./landing.css";

type Props = {
  language: AppLanguage;
  onChangeLanguage: (language: AppLanguage) => void;
  categories: CategoryItem[];
  children: React.ReactNode;
};

const LANGUAGES: Array<[AppLanguage, string]> = [["mr", "मराठी"], ["hi", "हिन्दी"], ["en", "English"]];

/** The front page in a browser: one stone, one street light, five days. The form waits behind one button. */
export function Landing({ language, onChangeLanguage, categories, children }: Props) {
  const w = LANDING[language];
  const page = useRef<HTMLDivElement>(null);
  const form = useRef<HTMLDialogElement>(null);
  const [answer, setAnswer] = useState<Answer>("open");
  const [picked, setPicked] = useState<ProblemName>("garbage");
  const wish = useRef<Wish>({ answer, days: 2, paused: false });
  const { days, department } = limitOf(picked, categories, language);
  useEffect(() => {
    Object.assign(wish.current, { answer, days });
  }, [answer, days]);
  useWorld(page, language, wish);

  // The person who came looks at the lamp again.
  useEffect(() => {
    if (answer !== "no") return;
    const timer = setTimeout(() => setAnswer("open"), 5000);
    return () => clearTimeout(timer);
  }, [answer]);

  const open = () => {
    wish.current.paused = true;
    form.current?.showModal();
  };

  return (
    <div className="ld" ref={page} tabIndex={-1} data-ink="light">
      <div className="ld-stage" aria-hidden="true">
        <canvas />
      </div>

      <header className="ld-bar">
        <div className="ld-brand">
          {language === "en" ? (
            <>
              <svg viewBox="0 0 64 76" aria-hidden="true" dangerouslySetInnerHTML={{ __html: MARK }} />
              <strong>Takrarsathi</strong>
            </>
          ) : (
            <svg viewBox={WORD_BOX} role="img" aria-label="Takrarsathi" dangerouslySetInnerHTML={{ __html: WORD }} />
          )}
          <span>{districtName(language)}</span>
        </div>
        <button type="button" className="ld-go ld-go-small" onClick={open}>{w.tellUs}</button>
        <div className="ld-languages">
          {LANGUAGES.map(([id, name]) => (
            <button key={id} type="button" lang={id} aria-pressed={id === language} onClick={() => onChangeLanguage(id)}>{name}</button>
          ))}
        </div>
      </header>

      <main>
        <section className="ld-scene ld-hero" data-scene>
          <div className="ld-text">
            <h1>{w.title.split(/(?<=\.) /).map((line) => <span key={line}>{line} </span>)}</h1>
            <p>{w.lead}</p>
            <button type="button" className="ld-go" onClick={open}>{w.tellUs}</button>
          </div>
        </section>

        {w.signs.map(([title, text], i) => (
          <section key={i} className="ld-scene" data-scene>
            <div className="ld-text">
              <h2>{title}</h2>
              <p aria-live={i === 3 ? "polite" : undefined}>{i < 3 || answer === "open" ? text : answer === "yes" ? w.closed : w.again}</p>
              {i === 3 ? (
                <div className="ld-answers" data-done={answer !== "open" || undefined}>
                  <button type="button" className="ld-go" disabled={answer !== "open"} onClick={() => setAnswer("yes")}>{w.yes}</button>
                  <button type="button" className="ld-no" disabled={answer !== "open"} onClick={() => setAnswer("no")}>{w.no}</button>
                </div>
              ) : null}
            </div>
          </section>
        ))}

        <section className="ld-scene ld-days" data-scene>
          <div className="ld-text">
            <h2>{w.daysTitle}</h2>
            <div role="radiogroup" aria-label={w.daysTitle} className="ld-options">
              {(Object.keys(PROBLEMS) as ProblemName[]).map((name) => (
                <label key={name}>
                  <input type="radio" name="ld-problem" checked={picked === name} onChange={() => setPicked(name)} />
                  <span>{PROBLEMS[name][language][0]}</span>
                </label>
              ))}
            </div>
            <p aria-live="polite">
              <span className="ld-sr">{`${days} ${days === 1 ? w.day : w.days}. `}</span>
              {w.goesTo}: <strong key={department}>{department}</strong>
            </p>
          </div>
        </section>

        <div className="ld-wall">
          <Said language={language} categories={categories} />
          <Hiding language={language} />
          <section className="ld-worries">
            {w.worries.map(([question, reply]) => (
              <div key={question}>
                <h2>{question}</h2>
                <p>{reply}</p>
              </div>
            ))}
          </section>
        </div>

        <section className="ld-scene ld-end" data-scene>
          <div className="ld-text">
            <h2>{w.endTitle}</h2>
            <button type="button" className="ld-go" onClick={open}>{w.tellUs}</button>
          </div>
          <footer>
            <p>{w.note}</p>
            <a href="https://nivaran-command-centre.vercel.app">{w.officers}</a>
          </footer>
        </section>
      </main>

      <dialog ref={form} className="ld-form" aria-label={w.tellUs} onClose={() => (wish.current.paused = false)} onClick={(event) => event.target === event.currentTarget && form.current?.close()}>
        <div className="ld-form-stone">
          <div className="ld-form-cap">
            <h2>{w.tellUs}</h2>
            <button type="button" onClick={() => form.current?.close()} aria-label={w.close}>
              <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true"><path d="M5 5l14 14M19 5L5 19" stroke="currentColor" strokeWidth="2.6" /></svg>
            </button>
          </div>
          {children}
        </div>
      </dialog>
      <svg width="0" height="0" className="ld-sr" aria-hidden="true">
        <filter id="ld-rough" x="-2%" y="-10%" width="104%" height="120%">
          <feTurbulence type="fractalNoise" baseFrequency="0.018 0.11" numOctaves="3" seed="4" />
          <feDisplacementMap in="SourceGraphic" scale="16" xChannelSelector="R" yChannelSelector="G" />
        </filter>
      </svg>
    </div>
  );
}

/** English names for when the server has not answered yet. */
const DEPARTMENTS: Record<string, string> = {
  D001: "Public Works Department",
  D002: "Water Supply Department",
  D003: "Sanitation Department",
  D005: "Electricity Distribution Department",
};

function limitOf(problem: ProblemName, categories: CategoryItem[], language: AppLanguage) {
  const [categoryId, departmentId, usual] = LIMITS[problem];
  const live = categories.find((c) => c.category_id === categoryId);
  return { days: live?.sla_days ?? usual, department: departmentName(departmentId, language, live?.responsible_department ?? DEPARTMENTS[departmentId]) };
}

/** True from the first time the element is on the screen. */
function useSeen<T extends HTMLElement>() {
  const spot = useRef<T>(null);
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    const watch = new IntersectionObserver(([entry]) => entry.isIntersecting && setSeen(true), { threshold: 0.45 });
    watch.observe(spot.current!);
    return () => watch.disconnect();
  }, []);
  return [spot, seen] as const;
}

/** A sentence arrives word by word, as if spoken. Then the brush marks what Takrarsathi took from it. */
function Said({ language, categories }: { language: AppLanguage; categories: CategoryItem[] }) {
  const w = LANDING[language];
  const [turn, setTurn] = useState(0);
  const [spot, seen] = useSeen<HTMLElement>();
  const { words, problem } = w.said[turn % w.said.length];
  const { days, department } = limitOf(problem, categories, language);
  let count = 0;
  return (
    <section className="ld-said" ref={spot} data-seen={seen || undefined}>
      <h2>{w.sayTitle}</h2>
      <blockquote key={`${language}${turn}`} aria-live="polite">
        {words.map(([text, part], i) => {
          const spoken = text.split(/(\s+)/).map((word, n) =>
            word.trim() ? <span key={n} className="ld-word" style={{ "--n": count++ } as React.CSSProperties}>{word}</span> : word
          );
          return part ? <Marked key={i} label={w.parts[part]} part={part}>{spoken}</Marked> : <React.Fragment key={i}>{spoken}</React.Fragment>;
        })}
      </blockquote>
      <div className="ld-result" key={turn}>
        <p>
          {PROBLEMS[problem][language][0]}, {department}, <strong>{days} {days === 1 ? w.day : w.days}</strong>
        </p>
        <button type="button" className="ld-no" onClick={() => setTurn(turn + 1)}>{w.another}</button>
      </div>
    </section>
  );
}

const Marked = ({ label, part, children }: { label: string; part: Part; children: React.ReactNode }) => (
  <span className="ld-mark" data-part={part}>
    {children}
    <small>{label}</small>
  </span>
);

/** A name painted on the wall. Whitewash goes over it, the way an old sign is covered. */
function Hiding({ language }: { language: AppLanguage }) {
  const w = LANDING[language];
  const [hidden, setHidden] = useState(false);
  return (
    <section className="ld-hiding">
      <div className="ld-name" data-hidden={hidden || undefined}>
        <span aria-hidden={hidden}>{w.person}</span>
        <span className="ld-lime" aria-hidden="true"><i /><i /><i /><i /></span>
        {hidden ? <span className="ld-sr">{w.hidden}</span> : null}
      </div>
      <div className="ld-aside">
        <h2>{w.nameTitle}</h2>
        <p>{w.nameText}</p>
        <button type="button" className="ld-go" aria-pressed={hidden} onClick={() => setHidden(!hidden)}>{hidden ? w.show : w.hide}</button>
      </div>
    </section>
  );
}
