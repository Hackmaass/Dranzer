import { StatusBar } from "expo-status-bar";
import React, { useCallback, useEffect, useState } from "react";
import { BackHandler, Modal, Platform, Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { citizenApi, watchConnection, type CategoryItem, type OpenQuestion } from "./src/api/client";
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
import { bodyFont, color, floating, ui } from "./src/theme";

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
    if (!offline && categories.length) return; // Opened without internet, the names of the types still have to come.
    const timer = setInterval(() => void connect(), 5000);
    return () => clearInterval(timer);
  }, [offline, categories.length, connect]);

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
  const { baseUrl, getActiveToken } = useCitizenAuth();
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
  const [questions, setQuestions] = useState<OpenQuestion[]>([]);
  const newest = chat.messages?.at(-1)?.id; // Every change of a case, and every reminder, is a message in the chat.
  useEffect(() => {
    const token = getActiveToken();
    if (!token || !newest) return;
    let here = true;
    citizenApi
      .getOpenQuestions(baseUrl, token)
      .then((all) => here && setQuestions(all))
      .catch(() => undefined); // The next message tries again.
    return () => {
      here = false;
    };
  }, [baseUrl, getActiveToken, newest, list, selected]);
  const turns = new Set([
    ...[...stages].filter(([, stage]) => stage === "fixed").map(([id]) => id),
    ...questions.filter((q) => q.question !== "fixed").map((q) => q.grievance_id),
  ]).size;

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
      <View>
        <View style={styles.plate}>
          {/* The chat has no title of its own, so the name is the title. */}
          <View {...(!list && !wide ? { role: "heading" as const, "aria-level": 1 } : null)}>
            <Brand onDark language={language} place={roomy ? districtName(language) : ""} small={width < 390 || (turns > 0 && !roomy)} />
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
              <Icon name="menu" tint={color.onPaint} />
            </Pressable>
          </View>
        </View>
      </View>
      <View role="main" style={styles.canvas}>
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
              categories={categories}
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
                questions={questions}
                selected={selected}
                onSelect={setSelected}
                onNew={wide ? undefined : () => setList(false)}
              />
            </Arrive>
          ) : null}
        </View>
      </View>
      {menu ? (
        <Menu language={language} onChangeLanguage={onChangeLanguage} onErase={chat.erase} unsent={chat.outgoing.length > 0} onClose={() => setMenu(false)} />
      ) : null}
    </SafeAreaView>
  );
}

function Menu({
  language,
  onChangeLanguage,
  onErase,
  unsent,
  onClose,
}: {
  language: AppLanguage;
  onChangeLanguage: (language: AppLanguage) => void;
  onErase: () => Promise<void>;
  /** A message still waits on this device. Logging out deletes it. */
  unsent: boolean;
  onClose: () => void;
}) {
  const { signOut, authMode } = useCitizenAuth();
  const t = TRANSLATIONS[language];
  const [asking, setAsking] = useState<"erase" | "logOut" | null>(null);

  const logOut = () => (authMode === "registered" && !unsent ? signOut() : setAsking("logOut"));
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
            <Text style={ui.body}>{asking === "erase" ? t.eraseNote : [unsent && t.logOutUnsent, authMode !== "registered" && t.logOutNote].filter(Boolean).join(" ")}</Text>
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

const WEB_FONTS: Array<[file: string, range: string]> = [
  ["anek-latin.woff2", "U+0020-007E, U+00A0-00B6, U+00B8-00FF, U+2010-2026, U+2212"],
  ["anek-devanagari.woff2", "U+0900-097F, U+200C-200D, U+20B9, U+25CC"],
];

export default function App() {
  useEffect(() => {
    if (Platform.OS !== "web" || typeof FontFace === "undefined") return;
    for (const [file, unicodeRange] of WEB_FONTS) {
      const face = new FontFace("Anek", `url(/fonts/${file})`, {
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

const styles = StyleSheet.create({
  app: { flex: 1, backgroundColor: color.room },
  beside: { flexDirection: "row-reverse" },
  side: { width: "38%", maxWidth: 560 },
  canvas: { flex: 1, overflow: "hidden", backgroundColor: color.canvas },
  fill: { flex: 1 },
  hidden: { display: "none" },
  plate: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8, paddingHorizontal: 16, paddingVertical: 10 },
  headerRight: { flexDirection: "row", alignItems: "center", gap: 6 },
  listButton: { flexDirection: "row", alignItems: "center", gap: 8, minHeight: 48, paddingHorizontal: 14, justifyContent: "center", borderRadius: 6, borderWidth: 1, borderColor: "rgba(255, 255, 255, 0.75)" },
  listText: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "600", color: color.onPaint },
  turns: { minWidth: 24, borderRadius: 4, overflow: "hidden", textAlign: "center", backgroundColor: color.yellow, fontFamily: bodyFont, fontSize: 15, lineHeight: 24, fontWeight: "700", color: color.ink },
  menuButton: { width: 48, height: 48, alignItems: "center", justifyContent: "center" },
  banner: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 16, paddingTop: 16 },
  shade: { ...StyleSheet.absoluteFill, backgroundColor: "rgba(14, 30, 64, 0.6)" },
  sheet: { position: "absolute", left: 0, right: 0, bottom: 0, maxWidth: 480, marginHorizontal: "auto", backgroundColor: color.surface, borderTopLeftRadius: 6, borderTopRightRadius: 6, boxShadow: floating, padding: 20, gap: 12 },
});
