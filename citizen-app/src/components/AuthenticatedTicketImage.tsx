import React, { useEffect, useState } from "react";
import { Image, Platform, StyleSheet, Text, View } from "react-native";
import { citizenApi } from "../api/client";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import { citizenBodyFont } from "../theme";

interface AuthenticatedTicketImageProps {
  grievanceId: string;
  kind: "before" | "after";
  mediaVersion?: string | null;
  label: string;
}

export function AuthenticatedTicketImage({
  grievanceId,
  kind,
  mediaVersion,
  label,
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
      <Text style={styles.label}>{label}</Text>
      {Platform.OS === "web" ? (
        loading ? (
          <Text style={styles.meta}>Loading photo...</Text>
        ) : error ? (
          <Text style={styles.error}>{error}</Text>
        ) : webObjectUrl ? (
          <Image source={{ uri: webObjectUrl }} style={styles.image} resizeMode="cover" />
        ) : (
          <Text style={styles.meta}>Photo unavailable.</Text>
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
        <Text style={styles.meta}>Sign in required to view photo.</Text>
      )}
      {Platform.OS !== "web" && error ? <Text style={styles.error}>{error}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    marginTop: 8,
    padding: 8,
    borderRadius: 8,
    backgroundColor: "#f8fafc",
    borderWidth: 1,
    borderColor: "#cbd5e1",
  },
  label: {
    fontFamily: citizenBodyFont,
    fontSize: 13,
    fontWeight: "700",
    color: "#334155",
    marginBottom: 6,
  },
  image: {
    width: "100%",
    height: 180,
    borderRadius: 8,
    backgroundColor: "#e2e8f0",
  },
  meta: {
    fontFamily: citizenBodyFont,
    fontSize: 13,
    color: "#64748b",
  },
  error: {
    fontFamily: citizenBodyFont,
    fontSize: 13,
    color: "#be123c",
  },
});
