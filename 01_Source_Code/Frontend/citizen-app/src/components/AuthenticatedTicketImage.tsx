import React, { useEffect, useState } from "react";
import { Image, Platform, StyleSheet, Text, View } from "react-native";
import { citizenApi } from "../api/client";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import type { Strings } from "../i18n/translations";
import { color, round, ui } from "../theme";
import { Skeleton } from "./ui";

interface AuthenticatedTicketImageProps {
  grievanceId: string;
  kind: "before" | "after";
  mediaVersion?: string | null;
  label: string;
  t: Strings;
}

export function AuthenticatedTicketImage({
  grievanceId,
  kind,
  mediaVersion,
  label,
  t,
}: AuthenticatedTicketImageProps) {
  const { baseUrl, token, getSessionId, isSessionCurrent, getActiveToken } = useCitizenAuth();
  const [webObjectUrl, setWebObjectUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(Platform.OS === "web");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (Platform.OS !== "web") {
      setLoading(false);
      setError(null);
      return;
    }

    const reqSession = getSessionId();
    const activeToken = getActiveToken();
    if (!activeToken || !token) {
      setWebObjectUrl(null);
      setLoading(false);
      return;
    }

    const controller = new AbortController();
    let createdUrl: string | null = null;
    setLoading(true);
    setError(null);
    setWebObjectUrl(null);

    citizenApi
      .fetchGrievanceMediaBlob(baseUrl, activeToken, grievanceId, kind, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted || !isSessionCurrent(reqSession)) return;
        if (!blob) {
          setWebObjectUrl(null);
          return;
        }
        createdUrl = URL.createObjectURL(blob);
        setWebObjectUrl(createdUrl);
      })
      .catch((err) => {
        if (controller.signal.aborted || !isSessionCurrent(reqSession)) return;
        setError(err instanceof Error ? err.message : "Failed to load evidence photo");
      })
      .finally(() => {
        if (!controller.signal.aborted && isSessionCurrent(reqSession)) {
          setLoading(false);
        }
      });

    return () => {
      controller.abort();
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [baseUrl, token, grievanceId, kind, mediaVersion, getSessionId, isSessionCurrent, getActiveToken]);

  const activeToken = getActiveToken();
  const nativeUri = citizenApi.getGrievanceMediaUrl(baseUrl, grievanceId, kind);

  return (
    <View style={styles.wrap}>
      <Text style={ui.strong}>{label}</Text>
      {Platform.OS === "web" ? (
        loading ? (
          <Skeleton height={200} />
        ) : error ? (
          <Text style={ui.small}>{t.photoMissing}</Text>
        ) : webObjectUrl ? (
          <Image source={{ uri: webObjectUrl }} accessibilityLabel={label} style={styles.image} resizeMode="cover" />
        ) : (
          <Text style={ui.small}>{t.photoMissing}</Text>
        )
      ) : activeToken ? (
        <Image
          key={`${grievanceId}:${kind}:${mediaVersion || "0"}`}
          source={{
            uri: nativeUri,
            headers: { Authorization: `Bearer ${activeToken}` },
          }}
          style={styles.image}
          resizeMode="cover"
          onError={() => setError("Failed to load evidence photo")}
        />
      ) : (
        <Text style={ui.small}>{t.errSession}</Text>
      )}
      {Platform.OS !== "web" && error ? <Text style={ui.small}>{t.photoMissing}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 8 },
  image: { width: "100%", height: 200, borderRadius: round.part, backgroundColor: color.line },
});
