import type { CSSProperties } from "react";
import type { Grievance } from "../lib/api";
import { useDistrict } from "../lib/district";
import { needsOfficerDecision } from "../lib/plainEnglish";

/** What public/district.webp shows (citizen-app/scripts/landing/rooms.py). Another district gets the places alone. */
export const PICTURE = { of: "Nanded", west: 76.8282, east: 78.4718, south: 18.1598, north: 20.0302 };

/** About the size of the map on the screen, in pixels. Only for finding names that would lie on each other. */
const [WIDE, HIGH] = [500, 602];
type Box = [left: number, top: number, right: number, bottom: number];
const meet = (a: Box, b: Box) => a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3];

/** Each name goes where it hides no circle and no other name. When there is no such side, it shows on hover. */
function sidesOf(places: Array<{ name: string; x: number; y: number }>): string[] {
  const circles = places.map(({ x, y }): Box => [x - 14, y - 14, x + 14, y + 14]);
  const names: Box[] = [];
  return places.map(({ name, x, y }, i) => {
    const w = name.length * 7.2 + 12;
    const sides: Array<[string, Box]> = [
      ["right", [x + 15, y - 10, x + 15 + w, y + 10]],
      ["left", [x - 15 - w, y - 10, x - 15, y + 10]],
      ["down", [x - w / 2, y + 14, x + w / 2, y + 35]],
      ["up", [x - w / 2, y - 35, x + w / 2, y - 14]],
    ];
    const free = sides.find(
      ([, box]) => box[0] > -16 && box[2] < WIDE + 24 && !names.some((other) => meet(box, other)) && !circles.some((other, j) => j !== i && meet(box, other))
    );
    if (free) names.push(free[1]);
    return free?.[0] ?? "none";
  });
}

/** Where the open complaints are. Gold: at least one waits for an officer. The place that is chosen filters the list beside the map. */
export function DistrictMap({ open, lit, chosen, onChoose }: { open: Grievance[]; lit: string | null; chosen: string | null; onChoose: (taluka: string | null) => void }) {
  const talukas = useDistrict();
  const places = talukas?.talukas ?? [];
  if (places.length < 2) return null;
  const drawn = talukas?.name.en === PICTURE.of;
  const lngs = places.map((p) => p.lng);
  const lats = places.map((p) => p.lat);
  const edge = drawn ? PICTURE : { west: Math.min(...lngs) - 0.1, east: Math.max(...lngs) + 0.1, south: Math.min(...lats) - 0.1, north: Math.max(...lats) + 0.1 };
  const all = places
    .map((p) => {
      const here = open.filter((g) => g.broad_location_taluka === p.name);
      return {
        name: p.name,
        n: here.length,
        waits: here.filter(needsOfficerDecision).length,
        left: (p.lng - edge.west) / (edge.east - edge.west),
        top: (edge.north - p.lat) / (edge.north - edge.south),
      };
    })
    .sort((a, b) => a.top - b.top);
  const busy = all.filter((p) => p.n > 0);
  const sides = sidesOf(busy.map((p) => ({ name: p.name, x: p.left * WIDE, y: p.top * HIGH })));
  const at = (p: { left: number; top: number }) => ({ left: `${p.left * 100}%`, top: `${p.top * 100}%` });
  return (
    <div className={`relative mx-auto aspect-[1000/1203] map-size ${drawn ? "bg-[url(/district.webp)] bg-contain" : ""}`} role="group" aria-label="Open complaints by taluka">
      {all.filter((p) => p.n === 0).map((p) => (
        <span key={p.name} title={`${p.name}: nothing open`} className="absolute -m-1 size-2 rounded-full border border-plate bg-white" style={at(p)} />
      ))}
      {busy.map((p, i) => (
        <button
          key={p.name}
          type="button"
          className="spot"
          style={{ ...at(p), "--i": i } as CSSProperties}
          data-waits={p.waits > 0 || undefined}
          data-on={lit === p.name || chosen === p.name || undefined}
          aria-pressed={chosen === p.name}
          aria-label={`${p.name}: ${p.n} open, ${p.waits} waiting for you`}
          onClick={() => onChoose(chosen === p.name ? null : p.name)}
        >
          <b aria-hidden="true">{p.n}</b>
          <span data-side={sides[i]} aria-hidden="true">{p.name}</span>
        </button>
      ))}
    </div>
  );
}
