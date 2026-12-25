import { createAudioPlayer, setAudioModeAsync, type AudioPlayer } from "expo-audio";
import * as Speech from "expo-speech";
import React, { useEffect, useRef, useState } from "react";
import { Platform, Text, View } from "react-native";
import { citizenApi, SpeechUnavailableError } from "../api/client";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import { errorText, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { color, ui } from "../theme";
import { Button } from "./ui";

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  const chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  let result = "";
  for (let i = 0; i < bytes.length; i += 3) {
    const b1 = bytes[i];
    const hasB2 = i + 1 < bytes.length;
    const hasB3 = i + 2 < bytes.length;
    const b2 = hasB2 ? bytes[i + 1] : 0;
    const b3 = hasB3 ? bytes[i + 2] : 0;

    result += chars[b1 >> 2];
    result += chars[((b1 & 3) << 4) | (b2 >> 4)];
    result += hasB2 ? chars[((b2 & 15) << 2) | (b3 >> 6)] : "=";
    result += hasB3 ? chars[b3 & 63] : "=";
  }
  return result;
}

export function TtsPlayButton({
  text,
  language,
}: {
  text: string;
  language: AppLanguage;
}) {
  const { baseUrl, token, getSessionId, isSessionCurrent, getActiveToken } = useCitizenAuth();
  const t = TRANSLATIONS[language];
  const [loading, setLoading] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const webAudioRef = useRef<HTMLAudioElement | null>(null);
  const webUrlRef = useRef<string | null>(null);
  const nativePlayerRef = useRef<AudioPlayer | null>(null);

  const stopPlayback = async () => {
    void Speech.stop();
    if (webAudioRef.current) {
      webAudioRef.current.pause();
      webAudioRef.current = null;
    }
    if (webUrlRef.current) {
      URL.revokeObjectURL(webUrlRef.current);
      webUrlRef.current = null;
    }
    if (nativePlayerRef.current) {
      try {
        nativePlayerRef.current.pause();
        nativePlayerRef.current.remove();
      } catch {
        // Ignore cleanup errors if already released.
      }
      nativePlayerRef.current = null;
    }
    setPlaying(false);
  };

  useEffect(() => {
    return () => {
      void stopPlayback();
    };
  }, []);

  /** Marathi and Hindi share a script, so either voice can read the other. */
  const speakOnDevice = async (words: string) => {
    const voices = await Speech.getAvailableVoicesAsync().catch(() => []);
    const wanted = language === "mr" ? ["mr", "hi"] : language === "hi" ? ["hi", "mr"] : ["en"];
    const code = voices.length === 0 ? wanted[0] : wanted.find((l) => voices.some((v) => v.language.startsWith(l)));
    if (!code) {
      setError(t.noVoice);
      return;
    }
    setPlaying(true);
    Speech.speak(words, {
      language: `${code}-IN`,
      onDone: () => setPlaying(false),
      onStopped: () => setPlaying(false),
      onError: () => {
        setPlaying(false);
        setError(t.noVoice);
      },
    });
  };

  const handlePress = async () => {
    if (playing) {
      await stopPlayback();
      return;
    }
    const reqSession = getSessionId();
    const activeToken = getActiveToken();
    if (!activeToken || !token || !text.trim()) return;

    setLoading(true);
    setError(null);
    try {
      const { bytes, contentType } = await citizenApi.synthesizeTts(
        baseUrl,
        activeToken,
        { text, language }
      );
      if (!isSessionCurrent(reqSession)) return;
      if (bytes.byteLength === 0) throw new SpeechUnavailableError(text);

      if (Platform.OS === "web") {
        const blob = new Blob([bytes], { type: contentType || "audio/mpeg" });
        const url = URL.createObjectURL(blob);
        const audioEl = new window.Audio(url);
        webUrlRef.current = url;
        webAudioRef.current = audioEl;
        audioEl.onended = () => {
          void stopPlayback();
        };
        audioEl.onerror = () => {
          if (isSessionCurrent(reqSession)) {
            setError(t.noVoice);
          }
          void stopPlayback();
        };
        await audioEl.play();
        if (!isSessionCurrent(reqSession)) {
          await stopPlayback();
          return;
        }
        setPlaying(true);
      } else {
        await setAudioModeAsync({
          allowsRecording: false,
          playsInSilentMode: true,
        });
        if (!isSessionCurrent(reqSession)) return;
        const dataUri = `data:${contentType || "audio/mpeg"};base64,${arrayBufferToBase64(bytes)}`;
        const player = createAudioPlayer(dataUri);
        nativePlayerRef.current = player;
        player.addListener("playbackStatusUpdate", (status) => {
          if (status.didJustFinish) {
            void stopPlayback();
          }
        });
        player.play();
        setPlaying(true);
      }
    } catch (err) {
      if (!isSessionCurrent(reqSession)) return;
      if (err instanceof SpeechUnavailableError) await speakOnDevice(err.text);
      else setError(errorText(err, language));
    } finally {
      if (isSessionCurrent(reqSession)) {
        setLoading(false);
      }
    }
  };

  return (
    <View>
      <Button
        label={loading ? t.loadingVoice : playing ? t.stopPlay : t.listen}
        busy={loading}
        onPress={() => void handlePress()}
        style={{ alignSelf: "flex-start" }}
      />
      {error ? <Text style={[ui.small, { color: color.amber, marginTop: 8 }]}>{error}</Text> : null}
    </View>
  );
}
