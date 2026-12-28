import { StatusBar } from "expo-status-bar";
import React, { useCallback, useEffect, useState } from "react";
import { BackHandler, Modal, Platform, Pressable, StyleSheet, Text, useWindowDimensions, View, type ViewStyle } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { citizenApi, watchConnection, type CategoryItem } from "./src/api/client";
import { useChat } from "./src/chat/useChat";
import { Brand } from "./src/components/Brand";
import { Icon } from "./src/components/Icon";
import { LanguageSelector } from "./src/components/LanguageSelector";
import { Arrive } from "./src/components/motion";
import { Button, Notice } from "./src/components/ui";
import { CitizenAuthProvider, useCitizenAuth } from "./src/context/CitizenAuthContext";
import { readLanguage, writeLanguage } from "./src/context/sessionStore";
import { deviceLanguage, districtName, setDistrict, TRANSLATIONS, type AppLanguage } from "./src/i18n/translations";
import { ChatScreen } from "./src/screens/ChatScreen";
import { MyTicketsScreen } from "./src/screens/MyTicketsScreen";
import { StartScreen } from "./src/screens/StartScreen";
import { bodyFont, color, ui } from "./src/theme";

function CitizenShell() {
  const { ready, baseUrl, token, sessionId } = useCitizenAuth();
  const [language, setLanguage] = useState<AppLanguage>(deviceLanguage);
  const [languageReady, setLanguageReady] = useState(false);
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    if (Platform.OS === "web") document.documentElement.lang = language;
  }, [language]);

  useEffect(() => {
    void readLanguage().then((saved) => {
      if (saved && saved in TRANSLATIONS) setLanguage(saved as AppLanguage);
      setLanguageReady(true);
    });
  }, []);

  const chooseLanguage = (next: AppLanguage) => {
    setLanguage(next);
    void writeLanguage(next);
  };

  useEffect(() => watchConnection((reachable) => setOffline(!reachable)), []);

  const connect = useCallback(async () => {
    try {
      const [places, all] = await Promise.all([citizenApi.getDistrict(baseUrl), citizenApi.getCategories(baseUrl)]);
      setDistrict(places);
      setCategories(all);
      setOffline(false);
    } catch {
      setOffline(true);
    }
  }, [baseUrl]);

  useEffect(() => {
    void connect();
  }, [connect]);

  useEffect(() => {
    if (!offline) return;
    const timer = setInterval(() => void connect(), 5000);
    return () => clearInterval(timer);
  }, [offline, connect]);

  if (!ready || !languageReady) return <View style={styles.app} />;
  const shared = { language, onChangeLanguage: chooseLanguage, offline, categories };
  return token ? (
    <Home key={sessionId} {...shared} />
  ) : (
    <StartScreen {...shared} />
  );
}

/** One chat. "My complaints" and the menu open above it, and the chat stays as it was. */
function Home({
  language,
  onChangeLanguage,
  offline,
  categories,
}: {
  language: AppLanguage;
  onChangeLanguage: (language: AppLanguage) => void;
  offline: boolean;
  categories: CategoryItem[];
}) {
  const t = TRANSLATIONS[language];
  const [list, setList] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [menu, setMenu] = useState(false);
  const { width } = useWindowDimensions();
  const roomy = width >= 420;
  const wide = width >= 1000; // The list stands beside the chat.
  const chatOpen = wide || !list;
  const chat = useChat(language, chatOpen, offline);
  // Work that is done waits for the person's yes. The newest card of each complaint knows it.
  const stages = new Map(chat.messages?.flatMap((m) => (m.case ? [[m.case.grievance_id, m.case.stage] as const] : [])));
  const turns = [...stages.values()].filter((stage) => stage === "fixed").length;

  useEffect(() => {
    if (!list || selected) return;
    const back = BackHandler.addEventListener("hardwareBackPress", () => {
      setList(false);
      return true;
    });
    return () => back.remove();
  }, [list, selected]);

  return (
    <SafeAreaView style={styles.app}>
      <StatusBar style="light" />
      <View style={styles.header}>
        <View style={styles.plate}>
          {/* The chat has no title of its own, so the name is the title. */}
          <View {...(!list && !wide ? { role: "heading" as const, "aria-level": 1 } : null)}>
            <Brand language={language} place={roomy ? districtName(language) : ""} />
          </View>
          <View style={styles.headerRight}>
            {wide ? null : (
              <Pressable
                accessibilityRole="button"
                onPress={() => {
                  setSelected(null);
                  setList(!list);
                }}
                style={styles.listButton}
              >
                <Text style={styles.listText}>{list ? t.backToChat : t.listTab}</Text>
                {turns && !list ? (
                  <Text accessibilityLabel={t.stFixed} style={styles.turns}>
                    {turns}
                  </Text>
                ) : null}
              </Pressable>
            )}
            <Pressable accessibilityRole="button" accessibilityLabel={t.more} onPress={() => setMenu(true)} style={styles.menuButton}>
              <Icon name="menu" tint={color.lime} />
            </Pressable>
          </View>
        </View>
      </View>
      <View role="main" style={[styles.canvas, WALL]}>
        {offline ? (
          <View style={styles.banner}>
            <Notice tone="attention">{t.offlineBanner}</Notice>
          </View>
        ) : null}
        <View style={[styles.fill, wide && styles.beside]}>
          <View style={[styles.fill, !chatOpen && styles.hidden]}>
            <ChatScreen
              chat={chat}
              active={chatOpen && !menu}
              language={language}
              onOpenCase={(id) => {
                setSelected(id);
                setList(true);
              }}
            />
          </View>
          {wide || list ? (
            <Arrive on={!wide} x={28} style={wide ? styles.side : styles.fill}>
              <MyTicketsScreen
                active
                language={language}
                categories={categories}
                news={chat.messages?.length}
                selected={selected}
                onSelect={setSelected}
                onNew={wide ? undefined : () => setList(false)}
              />
            </Arrive>
          ) : null}
        </View>
      </View>
      {menu ? (
        <Menu language={language} onChangeLanguage={onChangeLanguage} onErase={chat.erase} onClose={() => setMenu(false)} />
      ) : null}
    </SafeAreaView>
  );
}

function Menu({
  language,
  onChangeLanguage,
  onErase,
  onClose,
}: {
  language: AppLanguage;
  onChangeLanguage: (language: AppLanguage) => void;
  onErase: () => Promise<void>;
  onClose: () => void;
}) {
  const { signOut, authMode } = useCitizenAuth();
  const t = TRANSLATIONS[language];
  const [asking, setAsking] = useState<"erase" | "logOut" | null>(null);

  const logOut = () => (authMode === "registered" ? signOut() : setAsking("logOut"));
  const confirm = () => {
    if (asking === "logOut") return signOut();
    void onErase().catch(() => {}).finally(onClose);
  };

  return (
    <Modal transparent animationType="fade" onRequestClose={onClose}>
      <Pressable accessibilityLabel={t.cancel} onPress={onClose} style={styles.shade} />
      <Arrive y={320} style={styles.sheet}>
        {asking ? (
          <>
            <Text style={ui.body}>{asking === "erase" ? t.eraseNote : t.logOutNote}</Text>
            <Button kind="primary" label={asking === "erase" ? t.eraseChat : t.logOut} onPress={confirm} />
          </>
        ) : (
          <>
            <LanguageSelector value={language} onChange={onChangeLanguage} />
            <Button label={t.eraseChat} onPress={() => setAsking("erase")} />
            <Button label={t.logOut} onPress={logOut} />
          </>
        )}
        <Button kind="quiet" label={t.cancel} onPress={onClose} />
      </Arrive>
    </Modal>
  );
}

/** Anek for reading, Yatra for what a sign painter would paint. */
const WEB_FONTS: Array<[file: string, range: string, family?: string]> = [
  ["yatra-latin.woff2", "U+0020-007E, U+00A0-00FF, U+2010-2026", "Yatra"],
  ["yatra-devanagari.woff2", "U+0900-097F, U+200C-200D, U+25CC", "Yatra"],
  ["anek-latin.woff2", "U+0020-007E, U+00A0-00B6, U+00B8-00FF, U+2010-2026, U+2212"],
  ["anek-devanagari.woff2", "U+0900-097F, U+200C-200D, U+20B9, U+25CC"],
];

export default function App() {
  useEffect(() => {
    if (Platform.OS !== "web" || typeof FontFace === "undefined") return;
    for (const [file, unicodeRange, family] of WEB_FONTS) {
      const face = new FontFace(family ?? "Anek", `url(/fonts/${file})`, family ? { unicodeRange } : {
        weight: "400 800",
        unicodeRange,
        // Its own metrics leave far more room below than above, so words sat too high in every button.
        ascentOverride: "100%",
        descentOverride: "36%",
      });
      document.fonts.add(face);
      void face.load().catch(() => {});
    }
  }, []);

  return (
    <SafeAreaProvider>
      <CitizenAuthProvider>
        <CitizenShell />
      </CitizenAuthProvider>
    </SafeAreaProvider>
  );
}

/** Whitewash. The Android app keeps the plain colour. */
const WALL = Platform.OS === "web" ? ({ backgroundImage: "url(/landing/wall.webp)", backgroundSize: "768px" } as unknown as ViewStyle) : undefined;

const styles = StyleSheet.create({
  app: { flex: 1, backgroundColor: color.ink },
  beside: { flexDirection: "row-reverse" },
  side: { width: "38%", maxWidth: 560, borderRightWidth: 2, borderRightColor: color.ink },
  canvas: { flex: 1, backgroundColor: color.canvas, overflow: "hidden" },
  fill: { flex: 1 },
  hidden: { display: "none" },
  /* The black cap of the stone. The wall below it is whitewashed. */
  header: { backgroundColor: color.ink },
  plate: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8, paddingLeft: 16, paddingRight: 8, paddingVertical: 8 },
  headerRight: { flexDirection: "row", alignItems: "center", gap: 4 },
  listButton: { flexDirection: "row", alignItems: "center", gap: 8, minHeight: 48, paddingHorizontal: 12, justifyContent: "center", borderRadius: 4, backgroundColor: color.lime },
  listText: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "700", color: color.ink },
  turns: { minWidth: 24, borderRadius: 4, overflow: "hidden", textAlign: "center", backgroundColor: color.yellow, fontFamily: bodyFont, fontSize: 15, lineHeight: 24, fontWeight: "700", color: color.ink },
  menuButton: { width: 48, height: 48, alignItems: "center", justifyContent: "center" },
  banner: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 16, paddingTop: 16 },
  shade: { ...StyleSheet.absoluteFill, backgroundColor: "rgba(8, 7, 5, 0.62)" },
  sheet: { position: "absolute", left: 0, right: 0, bottom: 0, width: "100%", maxWidth: 720, marginHorizontal: "auto", backgroundColor: color.surface, borderTopLeftRadius: 4, borderTopRightRadius: 4, padding: 16, paddingBottom: 32, gap: 12 },
});
