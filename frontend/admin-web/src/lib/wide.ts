import { useSyncExternalStore } from "react";

const watch = (query: string) => {
  const media = window.matchMedia(query);
  const follow = (changed: () => void) => {
    media.addEventListener("change", changed);
    return () => media.removeEventListener("change", changed);
  };
  return () => useSyncExternalStore(follow, () => media.matches);
};
/** Room for the list, the complaint and the decision side by side. The same width as Tailwind's "xl". */
export const useWide = watch("(width >= 80rem)");
/** Room for the whole menu at the side, with the pages of the open place. The same width as Tailwind's "2xl". */
export const useMenu = watch("(width >= 96rem)");
