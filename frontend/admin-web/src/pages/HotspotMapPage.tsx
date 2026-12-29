import { useDistrict } from "../lib/district";
import { useEffect, useState } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import { LoadFailed, PageSkeleton } from "../components/ui";
import { RecurringPlaces } from "../components/RecurringPlaces";
import { api, type Category, type HotspotTaluka, type Officer } from "../lib/api";

interface HotspotMapPageProps {
  token: string;
  officer: Officer;
  categories: Category[];
  notify: (text: string) => void;
}

export function HotspotMapPage({ token, officer, categories, notify }: HotspotMapPageProps) {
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

  if (failed && !loading) return <LoadFailed title="District map" what="The map" onRetry={() => setAttempt((n) => n + 1)} />;
  if (loading || !district) {
    return <PageSkeleton />;
  }

  return (
    <div className="space-y-6 text-sm">
      <header className="room">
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
                    color: hasAlert ? "#B3201E" : "#1A4BBF",
                    fillColor: hasAlert ? "#FF8478" : "#62B5FF",
                    fillOpacity: 0.55,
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
                    color: "#0E1E40",
                    fillColor: "#FFC533",
                    fillOpacity: 0.9,
                  }}
                >
                  <Popup>
                    <div className="text-xs space-y-1">
                      <div className="whitespace-nowrap font-semibold">{pin.grievance_id}</div>
                      <div>
                        {pin.category_id}, {pin.locality}
                      </div>
                      <div>Status: {pin.status}</div>
                    </div>
                  </Popup>
                </CircleMarker>
              ))
            )}
          </MapContainer>
        </div>

        <div className="panel px-6 py-4 overflow-y-auto max-h-[min(60vh,560px)]">
          <h2 className="mb-2 font-semibold">By taluka</h2>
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
      {officer.may.includes("supervise") && <RecurringPlaces token={token} categories={categories} notify={notify} />}
    </div>
  );
}
