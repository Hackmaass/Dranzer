import { loadAsync } from "expo-font";
import { useEffect, useState } from "react";

/** The tall letters of the titles. They are in the app, so this takes a moment. Without them the phone's own letters are shown. */
export function useLetters(): boolean {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    void loadAsync({ Tall: require("../assets/fonts/tall.ttf") })
      .catch(() => undefined)
      .finally(() => setReady(true));
  }, []);
  return ready;
}
