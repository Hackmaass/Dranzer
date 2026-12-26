import { useEffect, useState } from "react";
import { api, type District } from "./api";

let loading: Promise<District> | null = null;

/** The district's names and places, read once from the server. Null until they arrive. */
export function useDistrict(): District | null {
  const [district, setDistrict] = useState<District | null>(null);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = () => {
      loading ??= api.getDistrict();
      loading.then(
        (d) => active && setDistrict(d),
        () => {
          loading = null;
          if (active) timer = setTimeout(load, 5000);
        }
      );
    };
    load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, []);
  return district;
}
