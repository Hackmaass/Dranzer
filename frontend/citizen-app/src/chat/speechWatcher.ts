const LONGEST_SECONDS = 29; // The quick listener on the server takes up to 30 seconds.
const PAUSE_SECONDS = 1.6; // Older people pause between words, so a short stop is not the end.
const PATIENCE_SECONDS = 8;

/** Decides from the loudness when a person has finished. Pure, so it can be checked without a microphone. */
export function speechWatcher() {
  let floor = -45;
  let loudSince = 0;
  let spokeUntil = 0;
  return (level: number, now: number): "wait" | "finished" | "nothing" => {
    // The room's own noise: follows quiet moments at once and loud ones slowly.
    floor = level < floor ? level : Math.min(floor + 0.05, -30);
    const voice = level > Math.max(floor + 10, -50);
    if (!voice) loudSince = 0;
    else {
      loudSince ||= now;
      if (now - loudSince >= 0.2 || spokeUntil) spokeUntil = now;
    }
    if (now >= LONGEST_SECONDS) return spokeUntil ? "finished" : "nothing";
    if (spokeUntil) return now - spokeUntil >= PAUSE_SECONDS ? "finished" : "wait";
    return now >= PATIENCE_SECONDS ? "nothing" : "wait";
  };
}
