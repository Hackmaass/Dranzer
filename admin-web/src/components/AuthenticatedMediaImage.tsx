import { useEffect, useState } from "react";
import { api } from "../lib/api";

interface AuthenticatedMediaImageProps {
  token: string;
  grievanceId: string;
  kind: "before" | "after";
  mediaVersion?: string | null;
  alt: string;
  className?: string;
}

export function AuthenticatedMediaImage({
  token,
  grievanceId,
  kind,
  mediaVersion,
  alt,
  className,
}: AuthenticatedMediaImageProps) {
  const [objectUrl, setObjectUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    let activeObjectUrl: string | null = null;
    setLoading(true);
    setError(null);
    setObjectUrl(null);

    api
      .fetchGrievanceMediaBlob(token, grievanceId, kind, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) return;
        if (!blob) {
          setObjectUrl(null);
          return;
        }
        activeObjectUrl = URL.createObjectURL(blob);
        setObjectUrl(activeObjectUrl);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : "Failed to load evidence image");
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => {
      controller.abort();
      if (activeObjectUrl) {
        URL.revokeObjectURL(activeObjectUrl);
      }
    };
  }, [token, grievanceId, kind, mediaVersion]);

  if (loading) {
    return <div className="text-xs text-slate-600">Loading authenticated evidence image...</div>;
  }
  if (error) {
    return <div className="text-xs text-rose-700">{error}</div>;
  }
  if (!objectUrl) {
    return <div className="text-xs text-slate-600">Evidence image unavailable.</div>;
  }
  return <img src={objectUrl} alt={alt} className={className} />;
}
