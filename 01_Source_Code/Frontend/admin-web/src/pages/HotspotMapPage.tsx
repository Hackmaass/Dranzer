import { useDistrict } from "../lib/district";
import type { CircleMarker as Circle, LatLngBoundsExpression, Map as LeafletMap } from "leaflet";
import { useEffect, useRef, useState } from "react";
import { AttributionControl, CircleMarker, ImageOverlay, MapContainer, Popup, TileLayer, Tooltip, useMapEvents } from "react-leaflet";
import { PICTURE } from "../components/DistrictMap";
import { LoadFailed, PageSkeleton } from "../components/ui";
import { LastingRepairs } from "../components/LastingRepairs";
import { RecurringPlaces } from "../components/RecurringPlaces";
import { api, type Category, type HotspotTaluka, type Officer } from "../lib/api";

interface HotspotMapPageProps {
  token: string;
  officer: Officer;
  categories: Category[];
  notify: (text: string) => void;
}

const RELIEF: LatLngBoundsExpression = [[PICTURE.south, PICTURE.west], [PICTURE.north, PICTURE.east]];
const OSM = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
/** From here on streets help more than hills. */
const STREETS = 11;

/** The district as the relief of the front page. Close to a town the streets take its place. */
function Ground({ relief }: { relief: boolean }) {
  const [zoom, setZoom] = useState(0);
  const map = useMapEvents({ zoomend: () => setZoom(map.getZoom()) });
  return relief && zoom < STREETS ? (
    <ImageOverlay url={`${import.meta.env.BASE_URL}district.webp`} bounds={RELIEF} attribution={OSM} />
  ) : (
    <TileLayer attribution={OSM} url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
  );
}

export function HotspotMapPage({ token, officer, categories, notify }: HotspotMapPageProps) {
  const district = useDistrict();
  const map = useRef<LeafletMap>(null);
  const circles = useRef(new Map<string, Circle>());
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

  const relief = district.name.en === PICTURE.of;
  const show = (t: HotspotTaluka) => {
    map.current?.panTo([t.lat, t.lng]);
    circles.current.get(t.taluka)?.openPopup();
  };

  return (
    <div className="text-sm">
      <div className="map-page">
        <div className="map-hold">
          <MapContainer
            ref={map}
            {...(relief ? { bounds: RELIEF, zoomSnap: 0.25 } : { center: district.map_center, zoom: 9 })}
            attributionControl={false}
            scrollWheelZoom={true}
            className="h-full w-full"
          >
            <AttributionControl prefix={false} />
            <Ground relief={relief} />

            {talukas.map((t) => {
              const radius = Math.min(26, 8 + t.live_count * 3 + Math.round(t.historical_count / 12));
              const hasAlert = t.escalated_count > 0 || t.sensitive_count > 0;
              return (
                <CircleMarker
                  key={t.taluka}
                  ref={(circle) => { if (circle) circles.current.set(t.taluka, circle); }}
                  center={[t.lat, t.lng]}
                  radius={radius}
                  pathOptions={{
                    color: hasAlert ? "#B3201E" : "#0b4a36",
                    fillColor: hasAlert ? "#FF8478" : "#7fc3a2",
                    fillOpacity: 0.55,
                  }}
                >
                  <Tooltip permanent direction="right" offset={[radius + 2, 0]} opacity={1} className={`map-name ${t.live_count ? "" : "max-md:hidden"}`}>{t.taluka}</Tooltip>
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
                    color: "#111f19",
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
        <div className="map-side">
          <h1 className="page-title">District map</h1>
          <p className="mt-2 text-slate-600">
            Larger circles have more complaints. Red circles include an urgent or sensitive one. Protected complaints show only the
            taluka, never the street.
          </p>
          <h2 className="section-title mb-1 mt-6">By taluka</h2>
          <div className="divide-y divide-slate-200">
            {talukas.map((t) => (
              <button key={t.taluka} type="button" className="flex min-h-11 w-full items-center justify-between py-2.5 text-left hover:bg-brand-50" onClick={() => show(t)}>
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
                    <span className="tag bg-amber-400 text-slate-900">
                      {t.escalated_count} may run late
                    </span>
                  )}
                </div>
              </button>
            ))}
          </div>
        </div>
      </div>
      <div className="sheet py-4">
      {officer.may.includes("supervise") && (
        <>
          <LastingRepairs token={token} categories={categories} />
          <RecurringPlaces token={token} categories={categories} notify={notify} />
        </>
      )}
      </div>
    </div>
  );
}
