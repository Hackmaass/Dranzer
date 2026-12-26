import { useDistrict } from "../lib/district";
import { useEffect, useState } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import { LoadFailed } from "../components/ui";
import { api, type HotspotTaluka } from "../lib/api";

interface HotspotMapPageProps {
  token: string;
}

export function HotspotMapPage({ token }: HotspotMapPageProps) {
  const district = useDistrict();
  const [talukas, setTalukas] = useState<HotspotTaluka[]>([]);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      try {
        const data = await api.getHotspots(token);
        if (active) setTalukas(data);
        if (active) setFailed(false);
      } catch {
        if (active) setFailed(true);
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [token, attempt]);

  if (failed && !loading) return <LoadFailed what="The map" onRetry={() => setAttempt((n) => n + 1)} />;
  if (loading || !district) {
    return <div className="text-xs text-slate-700">Loading the map…</div>;
  }

  return (
    <div className="space-y-6 text-sm">
      <header>
        <h1 className="page-title">District map</h1>
        <p className="prose-line mt-1 text-sm text-slate-600">
          Larger circles have more complaints. Red circles include an urgent or sensitive one. Protected
          complaints show only the taluka, never the street.
        </p>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="panel lg:col-span-2 overflow-hidden h-[min(60vh,560px)]">
          <MapContainer
            center={district.map_center}
            zoom={9}
            scrollWheelZoom={true}
            className="h-full w-full"
          >
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />

            {talukas.map((t) => {
              const radius = Math.min(26, 8 + t.live_count * 3 + Math.round(t.historical_count / 12));
              const hasAlert = t.escalated_count > 0 || t.sensitive_count > 0;
              return (
                <CircleMarker
                  key={t.taluka}
                  center={[t.lat, t.lng]}
                  radius={radius}
                  pathOptions={{
                    color: hasAlert ? "#A61B1B" : "#0B5D3B",
                    fillColor: hasAlert ? "#E9AFAB" : "#7DB395",
                    fillOpacity: 0.45,
                  }}
                >
                  <Popup>
                    <div className="text-xs space-y-1">
                      <div className="font-semibold">{t.taluka}</div>
                      <div>Past complaints: {t.historical_count}</div>
                      <div>New complaints: {t.live_count}</div>
                      <div>Sensitive: {t.sensitive_count}</div>
                      <div>Delay risk: {t.escalated_count}</div>
                    </div>
                  </Popup>
                </CircleMarker>
              );
            })}

            {talukas.flatMap((t) =>
              t.civic_pins.map((pin) => (
                <CircleMarker
                  key={pin.grievance_id}
                  center={[pin.lat, pin.lng]}
                  radius={5}
                  pathOptions={{
                    color: "#14211B",
                    fillColor: "#8A4B08",
                    fillOpacity: 0.9,
                  }}
                >
                  <Popup>
                    <div className="text-xs space-y-1">
                      <div className="font-mono font-semibold">{pin.grievance_id}</div>
                      <div>
                        {pin.category_id} · {pin.locality}
                      </div>
                      <div>Status: {pin.status}</div>
                    </div>
                  </Popup>
                </CircleMarker>
              ))
            )}
          </MapContainer>
        </div>

        <div className="bg-white border border-brand-200 rounded-xl px-6 py-4 overflow-y-auto max-h-[min(60vh,560px)]">
          <h3 className="font-semibold text-slate-900 mb-2">By taluka</h3>
          <div className="divide-y divide-slate-200">
            {talukas.map((t) => (
              <div key={t.taluka} className="py-2 flex items-center justify-between">
                <div>
                  <div className="font-medium text-slate-800">{t.taluka}</div>
                  <div className="text-xs text-slate-700">
                    {t.live_count} new, {t.historical_count} past
                  </div>
                </div>
                <div className="text-right text-xs">
                  {t.sensitive_count > 0 && (
                    <span className="tag bg-slate-100 text-slate-700 mr-1">
                      {t.sensitive_count} sensitive
                    </span>
                  )}
                  {t.escalated_count > 0 && (
                    <span className="tag bg-amber-50 text-amber-800">
                      {t.escalated_count} at risk
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
