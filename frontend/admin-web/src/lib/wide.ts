import { useSyncExternalStore } from "react";

/** Room for the list, the complaint and the decision side by side. The same width as Tailwind's "xl". */
const wide = window.matchMedia("(width >= 80rem)");
const follow = (changed: () => void) => {
  wide.addEventListener("change", changed);
  return () => wide.removeEventListener("change", changed);
};
export const useWide = () => useSyncExternalStore(follow, () => wide.matches);
