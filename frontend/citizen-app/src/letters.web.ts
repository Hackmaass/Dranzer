import { useEffect } from "react";

const WEB_FONTS: Array<[file: string, range: string, family?: string]> = [
  ["league-gothic.woff2", "U+0020-007E, U+00A0, U+2013-2026", "Tall"],
  ["teko.woff2", "U+0900-097F, U+200C-200D, U+25CC", "Tall"],
  ["anek-latin.woff2", "U+0020-007E, U+00A0-00B6, U+00B8-00FF, U+2010-2026, U+2212"],
  ["anek-devanagari.woff2", "U+0900-097F, U+200C-200D, U+20B9, U+25CC"],
];

/** A browser draws the page at once and changes the letters when they come. */
export function useLetters(): boolean {
  useEffect(() => {
    if (typeof FontFace === "undefined") return;
    for (const [file, unicodeRange, family = "Anek"] of WEB_FONTS) {
      const face = new FontFace(family, `url(/fonts/${file})`, {
        weight: "400 800",
        unicodeRange,
        // Its own metrics leave far more room below than above, so words sat too high in every button.
        ...(family === "Anek" && { ascentOverride: "100%", descentOverride: "36%" }),
      });
      document.fonts.add(face);
      void face.load().catch(() => {});
    }
  }, []);
  return true;
}
