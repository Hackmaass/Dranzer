import { AudioModule, RecordingPresets, requestRecordingPermissionsAsync, setAudioModeAsync, type AudioRecorder } from "expo-audio";
import { Platform } from "react-native";
import { blobToBase64 } from "../api/client";
import { speechWatcher } from "./speechWatcher";

export interface VoiceClip {
  base64: string;
  mimeType: string;
  seconds: number;
}

export interface Recording {
  /** How loud it is now, in decibels: about -60 is quiet, -20 is a voice near the phone. */
  level: () => number;
  seconds: () => number;
  stop: () => Promise<VoiceClip | null>;
  cancel: () => void;
}

export class MicrophoneDenied extends Error {}

const MIN_SECONDS = 0.5;

async function onWeb(): Promise<Recording> {
  const stream = await navigator.mediaDevices
    .getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
    .catch((err: unknown) => {
      throw err instanceof Error && err.name === "NotAllowedError" ? new MicrophoneDenied() : err;
    });
  const context = new AudioContext();
  const analyser = context.createAnalyser();
  analyser.fftSize = 1024;
  context.createMediaStreamSource(stream).connect(analyser);
  const samples = new Float32Array(analyser.fftSize);
  const recorder = new MediaRecorder(stream);
  const chunks: Blob[] = [];
  recorder.ondataavailable = (event) => void (event.data.size > 0 && chunks.push(event.data));
  recorder.start();
  const startedAt = Date.now();
  const seconds = () => (Date.now() - startedAt) / 1000;
  const free = () => {
    stream.getTracks().forEach((track) => track.stop());
    if (context.state !== "closed") void context.close();
  };
  return {
    seconds,
    level: () => {
      analyser.getFloatTimeDomainData(samples);
      const power = samples.reduce((sum, value) => sum + value * value, 0) / samples.length;
      return 10 * Math.log10(power + 1e-9);
    },
    stop: async () => {
      const length = seconds();
      if (recorder.state === "inactive") return null;
      await new Promise<void>((resolve) => {
        recorder.onstop = () => resolve();
        recorder.stop();
      });
      free();
      const mimeType = recorder.mimeType || "audio/webm";
      return length < MIN_SECONDS ? null : { base64: await blobToBase64(new Blob(chunks, { type: mimeType })), mimeType, seconds: length };
    },
    cancel: () => {
      if (recorder.state !== "inactive") recorder.stop();
      free();
    },
  };
}

async function onPhone(): Promise<Recording> {
  if (!(await requestRecordingPermissionsAsync()).granted) throw new MicrophoneDenied();
  await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
  const recorder: AudioRecorder = new AudioModule.AudioRecorder({
    ...RecordingPresets.HIGH_QUALITY,
    // Speech needs no more, and a small file is sent quickly on a weak connection.
    numberOfChannels: 1,
    sampleRate: 16000,
    bitRate: 48000,
    isMeteringEnabled: true,
  });
  await recorder.prepareToRecordAsync();
  recorder.record();
  const startedAt = Date.now();
  const seconds = () => (Date.now() - startedAt) / 1000;
  let ended = false;
  return {
    seconds,
    level: () => (ended ? -160 : (recorder.getStatus().metering ?? -160)),
    stop: async () => {
      const length = seconds();
      if (ended) return null;
      ended = true;
      await recorder.stop();
      await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
      if (!recorder.uri || length < MIN_SECONDS) return null;
      const blob = await (await fetch(recorder.uri)).blob();
      return { base64: await blobToBase64(blob), mimeType: "audio/mp4", seconds: length };
    },
    cancel: () => {
      if (ended) return;
      ended = true;
      void recorder.stop().catch(() => {});
    },
  };
}

/** Start listening. Whoever starts it must call `stop` or `cancel`, which frees the microphone. */
export const startRecording = (): Promise<Recording> => (Platform.OS === "web" ? onWeb() : onPhone());

/** Wait until the person has spoken and stopped. Null: nobody spoke, or it was cancelled. */
export async function untilSilence(recording: Recording, cancelled: () => boolean): Promise<VoiceClip | null> {
  const watch = speechWatcher();
  for (;;) {
    await new Promise((resolve) => setTimeout(resolve, 100));
    const verdict = cancelled() ? "nothing" : watch(recording.level(), recording.seconds());
    if (verdict === "nothing") {
      recording.cancel();
      return null;
    }
    if (verdict === "finished") return recording.stop();
  }
}
