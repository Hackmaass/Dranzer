import { useCallback, useEffect, useRef, useState } from "react";
import { citizenApi, type ChatMessage, type ChatTurn } from "../api/client";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import { TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { MicrophoneDenied, startRecording, untilSilence, type Recording } from "./recorder";
import type { Chat, Saying } from "./useChat";
import { playSound, speakOnDevice, stopSound, unlockSound, type Played, type Sound } from "./voice";

export type TalkState = "off" | "speaking" | "listening" | "thinking";
export type TalkProblem = "micDenied" | "micFailed" | "noVoice" | null;

const SILENT_ROUNDS = 3;
/** After this silence an old person asks "Hello?". Then we say "One moment, please". */
const LONG_WAIT_MS = 2_500;

const lastWords = (messages: ChatMessage[] | null | undefined) => {
  const last = messages?.findLast((message) => message.from === "helper");
  return last ? last.say || last.text : "";
};

/** Reads a text aloud: with the server's voice, or with the phone's own when the server has none. */
function useSpeaker(language: AppLanguage) {
  const { baseUrl, getActiveToken } = useCitizenAuth();
  return useCallback(
    async (text: string, stillWanted: () => boolean): Promise<Played> => {
      const token = getActiveToken();
      if (!token || !text) return "done";
      const sound = await citizenApi.speak(baseUrl, token, { text, language }).catch(() => null);
      if (!stillWanted()) return "stopped";
      const played = sound ? await playSound(sound) : "silent";
      return played === "silent" && stillWanted() ? speakOnDevice(text, language) : played;
    },
    [baseUrl, language, getActiveToken]
  );
}

/** The small Listen button. A second tap stops it. */
export function useReader(language: AppLanguage) {
  const speakText = useSpeaker(language);
  const [reading, setReading] = useState<string | null>(null);
  const [silent, setSilent] = useState(false);
  const wanted = useRef<object | null>(null);

  const stop = useCallback(() => {
    if (wanted.current) stopSound();
    wanted.current = null;
    setReading(null);
  }, []);
  useEffect(() => stop, [stop]);

  const read = async (id: string, text: string) => {
    if (reading === id) return stop();
    stop();
    unlockSound();
    setSilent(false);
    const mine = (wanted.current = {});
    setReading(id);
    const played = await speakText(text, () => wanted.current === mine);
    if (wanted.current !== mine) return;
    wanted.current = null;
    setReading(null);
    setSilent(played === "silent");
  };
  return { reading, silent, read, stop };
}

/** "Talk with me": the helper speaks, listens until the person stops, answers, and so on until one tap ends it. */
export function useTalk(chat: Chat, language: AppLanguage) {
  const { baseUrl, getActiveToken } = useCitizenAuth();
  const [state, setState] = useState<TalkState>("off");
  const [problem, setProblem] = useState<TalkProblem>(null);
  const round = useRef(0); // Grows when the conversation by voice ends, so an old loop knows it is over.
  const running = useRef(false);
  const tapped = useRef<Saying | null>(null);
  const recording = useRef<Recording | null>(null);
  const oneMoment = useRef<Sound | null>(null); // Fetched at the start: later it is needed because the internet is slow.
  const latest = useRef(chat);
  latest.current = chat;

  const speakText = useSpeaker(language);

  const stop = useCallback(() => {
    round.current += 1;
    running.current = false;
    tapped.current = null;
    recording.current?.cancel();
    recording.current = null;
    stopSound();
    setState("off");
  }, []);

  useEffect(() => stop, [stop]);

  const start = async () => {
    stop();
    unlockSound();
    setProblem(null);
    const mine = round.current;
    const on = () => round.current === mine;
    running.current = true;
    const token = getActiveToken();
    oneMoment.current = null;
    if (token)
      void citizenApi
        .speak(baseUrl, token, { text: TRANSLATIONS[language].oneMoment, language })
        .then((sound) => on() && (oneMoment.current = sound))
        .catch(() => {});

    const speak = async (turn: ChatTurn | null, text: string) => {
      setState("speaking");
      const sound = turn?.speech;
      const played = sound
        ? await playSound({ base64: sound.audio_base64, mimeType: sound.mime_type })
        : await speakText(text, on);
      if (on() && played === "silent") setProblem("noVoice");
    };
    const ask = async (saying: Saying) => {
      setState("thinking");
      let bridge: Promise<unknown> | undefined;
      const late = setTimeout(() => {
        if (on() && oneMoment.current) bridge = playSound(oneMoment.current);
      }, LONG_WAIT_MS);
      const turn = await latest.current.say(saying, true);
      clearTimeout(late);
      await bridge; // Let it finish: half a sentence sounds broken.
      return turn;
    };

    await speak(null, lastWords(latest.current.messages));
    for (let silent = 0; on() && silent < SILENT_ROUNDS; ) {
      let saying = tapped.current;
      tapped.current = null;
      if (!saying) {
        setState("listening");
        try {
          const now = await startRecording();
          if (!on()) return now.cancel();
          recording.current = now;
          const clip = await untilSilence(now, () => !on() || tapped.current !== null);
          recording.current = null;
          if (clip) saying = { clip };
        } catch (error) {
          if (!on()) return;
          stop();
          return setProblem(error instanceof MicrophoneDenied ? "micDenied" : "micFailed");
        }
        if (!saying) {
          if (!tapped.current) silent += 1;
          continue;
        }
      }
      if (!on()) return;
      const turn = await ask(saying);
      if (!on()) return;
      // Noise is not a word. Three rounds without one and the microphone goes off.
      silent = turn && !turn.messages.some((message) => message.from === "me") ? silent + 1 : 0;
      if (turn) await speak(turn, lastWords(turn.messages));
    }
    if (on()) stop();
  };

  /** A tap or typed words while we talk: they go first, and the answer is spoken too. */
  const say = (saying: Saying) => {
    if (!running.current) return void latest.current.say(saying);
    tapped.current = saying;
    stopSound();
  };

  const level = () => recording.current?.level() ?? -160;

  return { state, problem, setProblem, start: () => void start(), stop, say, level };
}
