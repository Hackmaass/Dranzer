import {
  AudioModule,
  createAudioPlayer,
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  type AudioPlayer,
  type AudioRecorder,
} from "expo-audio";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { Platform, StyleSheet, Text, View } from "react-native";
import type { Strings } from "../i18n/translations";
import { color, ui } from "../theme";
import { Button, UndoRow } from "./ui";

export interface VoiceClip {
  base64: string;
  mimeType: string;
  uri: string;
  seconds: number;
}

const MAX_SECONDS = 60;

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => {
      const result = String(reader.result || "");
      resolve(result.includes(",") ? result.split(",")[1] : result);
    };
    reader.onerror = reject;
    reader.readAsDataURL(blob);
  });
}

const clock = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

export function VoiceRecorder({
  clip,
  onChange,
  t,
}: {
  clip: VoiceClip | null;
  onChange: (clip: VoiceClip | null) => void;
  t: Strings;
}) {
  const [recording, setRecording] = useState(false);
  const [starting, setStarting] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [removed, setRemoved] = useState<VoiceClip | null>(null);
  const [error, setError] = useState<string | null>(null);

  const native = useRef<AudioRecorder | null>(null);
  const web = useRef<MediaRecorder | null>(null);
  const startedAt = useRef(0);
  const player = useRef<AudioPlayer | null>(null);
  const mounted = useRef(true);
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;

  const stopPlaying = useCallback(() => {
    try {
      player.current?.pause();
      player.current?.remove();
    } catch {
      // The player was already released.
    }
    player.current = null;
    if (mounted.current) setPlaying(false);
  }, []);

  const deliver = useCallback(async (blob: Blob, mimeType: string, uri: string) => {
    const length = Math.min(MAX_SECONDS, Math.max(1, Math.round((Date.now() - startedAt.current) / 1000)));
    const base64 = await blobToBase64(blob);
    if (mounted.current) onChangeRef.current({ base64, mimeType, uri, seconds: length });
  }, []);

  const stop = useCallback(async () => {
    setRecording(false);
    if (web.current) {
      web.current.stop();
      web.current = null;
      return;
    }
    const rec = native.current;
    native.current = null;
    if (!rec) return;
    try {
      await rec.stop();
      await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
      if (rec.uri) {
        const blob = await (await fetch(rec.uri)).blob();
        await deliver(blob, "audio/mp4", rec.uri);
      }
    } catch {
      if (mounted.current) setError(t.micFailed);
    }
  }, [deliver, t.micFailed]);

  useEffect(() => {
    if (!recording) return;
    const timer = setInterval(() => {
      const elapsed = Math.floor((Date.now() - startedAt.current) / 1000);
      setSeconds(Math.min(elapsed, MAX_SECONDS));
      if (elapsed >= MAX_SECONDS) void stop();
    }, 250);
    return () => clearInterval(timer);
  }, [recording, stop]);

  // Leaving the page must always free the microphone.
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      web.current?.stop();
      web.current = null;
      void native.current?.stop().catch(() => {});
      native.current = null;
      stopPlaying();
    };
  }, [stopPlaying]);

  const start = async () => {
    setError(null);
    setRemoved(null);
    setSeconds(0);
    setStarting(true);
    try {
      if (Platform.OS === "web") {
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        const free = () => stream.getTracks().forEach((track) => track.stop());
        if (!mounted.current) return free();
        const recorder = new MediaRecorder(stream);
        const chunks: Blob[] = [];
        recorder.ondataavailable = (evt) => {
          if (evt.data.size > 0) chunks.push(evt.data);
        };
        recorder.onstop = () => {
          free();
          if (!mounted.current) return;
          const mimeType = recorder.mimeType || "audio/webm";
          const blob = new Blob(chunks, { type: mimeType });
          void deliver(blob, mimeType, URL.createObjectURL(blob));
        };
        recorder.start();
        web.current = recorder;
      } else {
        const permission = await requestRecordingPermissionsAsync();
        if (!permission.granted) {
          setError(t.micDenied);
          return;
        }
        await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
        const recorder = new AudioModule.AudioRecorder(RecordingPresets.HIGH_QUALITY);
        await recorder.prepareToRecordAsync();
        if (!mounted.current) return;
        recorder.record();
        native.current = recorder;
      }
      startedAt.current = Date.now();
      setRecording(true);
    } catch (err) {
      const denied = err instanceof Error && err.name === "NotAllowedError";
      if (mounted.current) setError(denied ? t.micDenied : t.micFailed);
    } finally {
      if (mounted.current) setStarting(false);
    }
  };

  const play = () => {
    if (playing || !clip) return stopPlaying();
    const next = createAudioPlayer(clip.uri);
    player.current = next;
    next.addListener("playbackStatusUpdate", (status) => {
      if (status.didJustFinish) stopPlaying();
    });
    next.play();
    setPlaying(true);
  };

  return (
    <View style={styles.wrap}>
      {recording ? (
        <>
          <View accessibilityLiveRegion="polite" style={styles.live}>
            <View style={styles.dot} />
            <Text style={ui.strong}>{t.recording}</Text>
            <Text style={[ui.body, styles.clock]}>
              {clock(seconds)} / {clock(MAX_SECONDS)}
            </Text>
          </View>
          <View style={styles.track}>
            <View style={[styles.bar, { width: `${(seconds / MAX_SECONDS) * 100}%` }]} />
          </View>
          <Button label={t.stop} onPress={() => void stop()} />
        </>
      ) : clip ? (
        <>
          <Text style={ui.strong}>
            {t.recorded} ({clock(clip.seconds)})
          </Text>
          <View style={styles.row}>
            <Button style={styles.grow} label={playing ? t.stopPlay : t.play} onPress={play} />
            <Button
              style={styles.grow}
              label={t.deleteItem}
              onPress={() => {
                stopPlaying();
                setRemoved(clip);
                onChange(null);
              }}
            />
          </View>
        </>
      ) : (
        <>
          <Button label={t.record} busy={starting} onPress={() => void start()} style={styles.record} />
          {removed ? (
            <UndoRow
              text={t.deleted}
              action={t.undo}
              onUndo={() => {
                onChange(removed);
                setRemoved(null);
              }}
            />
          ) : null}
        </>
      )}
      {error ? (
        <Text role="alert" style={[ui.body, { color: color.amber }]}>
          {error}
        </Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 12 },
  record: { minHeight: 64, borderColor: color.brand, backgroundColor: color.brandTint },
  live: { flexDirection: "row", alignItems: "center", gap: 8 },
  dot: { width: 12, height: 12, borderRadius: 6, backgroundColor: color.red },
  clock: { marginLeft: "auto", fontVariant: ["tabular-nums"] },
  track: { height: 8, borderRadius: 4, backgroundColor: color.line, overflow: "hidden" },
  bar: { height: 8, backgroundColor: color.brand },
  row: { flexDirection: "row", gap: 8 },
  grow: { flex: 1 },
});
