import { StatusBar } from "expo-status-bar";
import React, { useCallback, useEffect, useState } from "react";
import { KeyboardAvoidingView, Modal, Platform, Pressable, StyleSheet, Text, useWindowDimensions, View, type LayoutChangeEvent } from "react-native";
import { SafeAreaProvider, SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { citizenApi, watchConnection, type CategoryItem, type OpenQuestion } from "./src/api/client";
import { useChat } from "./src/chat/useChat";
import { BackButton, useBack } from "./src/components/Back";
import { Brand } from "./src/components/Brand";
import { Icon } from "./src/components/Icon";
import { LanguageSelector } from "./src/components/LanguageSelector";
import { Arrive, Slide } from "./src/components/motion";
import { Button, Notice } from "./src/components/ui";
import { CitizenAuthProvider, useCitizenAuth } from "./src/context/CitizenAuthContext";
import { readLanguage, writeLanguage } from "./src/context/sessionStore";
import { deviceLanguage, districtName, setDistrict, TRANSLATIONS, type AppLanguage } from "./src/i18n/translations";
import { ChatScreen } from "./src/screens/ChatScreen";
import { MyTicketsScreen } from "./src/screens/MyTicketsScreen";
import { StartScreen } from "./src/screens/StartScreen";
import { takeWantList } from "./src/destination";
import { useLetters } from "./src/letters";
import { bodyFont, color, floating, Inside, pane, round, ui, WIDE } from "./src/theme";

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
    if (!offline && !categories.length) void connect(); // At the start, and as soon as the internet is back.
  }, [offline, categories.length, connect]);

  useEffect(() => {
    if (!offline && categories.length) return; // Opened without internet, the names of the types still have to come.
    const timer = setInterval(() => void connect(), 5000);
    return () => clearInterval(timer);
  }, [offline, categories.length, connect]);

  if (!ready || !languageReady) return <View style={styles.wait} />;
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
  const [startsWithList] = useState(takeWantList);
  const [list, setList] = useState(startsWithList);
  const [selected, setSelected] = useState<string | null>(null);
  const [fromChat, setFromChat] = useState(false); // Where the open complaint was opened. Back returns there.
  const [menu, setMenu] = useState(false);
  const [top, setTop] = useState(0); // How far below the top of the screen the chat begins. The keyboard is measured from there.
  const { width } = useWindowDimensions();
  const wide = width >= WIDE; // The list stands beside the chat, and an open complaint in the place of the chat.
  const chatOpen = wide ? !selected : !list;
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

  const menuButton = (
    <Pressable accessibilityRole="button" accessibilityLabel={t.more} onPress={() => setMenu(true)} style={styles.menuButton}>
      <Icon name="menu" tint={color.ink} />
    </Pressable>
  );

  /** From a complaint to where it was opened, from the list to the chat. In the chat the phone's Back key leaves the app. */
  const goBack = () => {
    if (!selected || fromChat) setList(false);
    setSelected(null);
  };
  useBack(wide ? selected !== null : list, goBack);

  return (
    <Inside.Provider value>
    <SafeAreaView style={styles.app}>
      <StatusBar style="dark" />
        {wide ? null : <View style={styles.plate}>
          {/* The chat has no title of its own, so the name is the title. */}
          {list ? (
            <BackButton label={t.back} onPress={goBack} />
          ) : (
            <View style={styles.name} role="heading" aria-level={1}>
              <Brand language={language} place={districtName(language)} small={width < 640} />
            </View>
          )}
          <HeaderTabs
              open={list ? 1 : 0}
              tabs={[
                { label: t.chatTab, spoken: list ? t.backToChat : undefined, onPress: () => setList(false) },
                {
                  label: t.listTab,
                  count: turns,
                  countSays: t.yourTurn,
                  onPress: () => {
                    setSelected(null);
                    setList(true);
                  },
                },
              ]}
            />
          {menuButton}
        </View>}
      <View role="main" style={styles.canvas} onLayout={(event) => setTop(event.nativeEvent.layout.y)}>
        {offline ? (
          <View style={styles.banner}>
            <Notice tone="attention">{t.offlineBanner}</Notice>
          </View>
        ) : null}
        <KeyboardAvoidingView behavior={Platform.OS === "web" ? undefined : "padding"} keyboardVerticalOffset={top} style={[styles.fill, wide && styles.beside]}>
          <View style={[styles.fill, !chatOpen && styles.hidden]}>
            <ChatScreen
              chat={chat}
              active={chatOpen && !menu}
              language={language}
              categories={categories}
              onOpenCase={(id) => {
                setSelected(id);
                setFromChat(true);
                setList(!wide);
              }}
            />
          </View>
          {wide || list ? (
            <Arrive key={wide ? "wide" : "phone"} on={!wide} x={28} style={wide ? [styles.both, selected && styles.fill] : styles.fill}>
              <MyTicketsScreen
                active
                language={language}
                categories={categories}
                news={chat.messages?.length}
                questions={questions}
                selected={selected}
                onSelect={(id) => {
                  setSelected(id);
                  setFromChat(false);
                }}
                onBack={goBack}
                onNew={wide ? undefined : () => setList(false)}
                column={
                  wide ? (
                    <View style={styles.sideHead}>
                      <Brand onDark language={language} place={districtName(language)} />
                      {menuButton}
                    </View>
                  ) : undefined
                }
              />
            </Arrive>
          ) : null}
        </KeyboardAvoidingView>
      </View>
      {menu ? (
        <Menu language={language} onChangeLanguage={onChangeLanguage} onErase={chat.erase} unsent={chat.outgoing.length > 0} onClose={() => setMenu(false)} />
      ) : null}
    </SafeAreaView>
    </Inside.Provider>
  );
}

type HeaderTab = { label: string; spoken?: string; count?: number; countSays?: string; onPress: () => void };

/** The two places of the app in one black pill. The gold one glides to the open place. */
function HeaderTabs({ open, tabs }: { open: number; tabs: HeaderTab[] }) {
  const [places, setPlaces] = useState<Array<{ x: number; width: number }>>([]);
  const stands = (i: number) => (event: LayoutChangeEvent) => {
    const { x, width } = event.nativeEvent.layout;
    setPlaces((all) => {
      const next = [...all];
      next[i] = { x, width };
      return next;
    });
  };
  const at = places[open];
  return (
    <View style={styles.middle}>
      <View role="navigation" style={styles.tabs}>
        {tabs.map(({ label, spoken, count, countSays, onPress }, i) => (
          <Pressable
            key={i}
            accessibilityRole="button"
            accessibilityLabel={spoken}
            {...({ "aria-current": i === open ? "page" : undefined } as object)}
            onLayout={stands(i)}
            onPress={onPress}
            style={styles.tab}
          >
            <Text numberOfLines={1} maxFontSizeMultiplier={1.05} style={styles.tabText}>{label}</Text>
            {count ? <Text maxFontSizeMultiplier={1.05} accessibilityLabel={`${count}, ${countSays}`} style={styles.turns}>{count}</Text> : null}
          </Pressable>
        ))}
        {at ? (
          <Slide x={at.x} width={at.width} style={styles.gold}>
            {tabs.map(({ label, count }, i) => (
              <View key={i} style={[styles.tab, places[i] && { position: "absolute", left: places[i].x }]}>
                <Text numberOfLines={1} maxFontSizeMultiplier={1.05} style={[styles.tabText, styles.tabTextOn]}>{label}</Text>
                {count ? <Text maxFontSizeMultiplier={1.05} style={[styles.turns, styles.turnsOn]}>{count}</Text> : null}
              </View>
            ))}
          </Slide>
        ) : null}
      </View>
    </View>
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
  const { bottom } = useSafeAreaInsets();
  const [asking, setAsking] = useState<"erase" | "logOut" | null>(null);

  const logOut = () => (authMode === "registered" && !unsent ? signOut() : setAsking("logOut"));
  const confirm = () => {
    if (asking === "logOut") return signOut();
    void onErase().catch(() => {}).finally(onClose);
  };

  return (
    <Modal transparent statusBarTranslucent navigationBarTranslucent animationType="fade" onRequestClose={asking ? () => setAsking(null) : onClose}>
      <Pressable accessibilityLabel={t.cancel} onPress={onClose} style={styles.shade} />
      <Arrive y={320} style={[styles.sheet, { paddingBottom: 20 + bottom }]}>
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
        <Button kind="quiet" label={asking ? t.back : t.cancel} onPress={asking ? () => setAsking(null) : onClose} />
      </Arrive>
    </Modal>
  );
}

export default function App() {
  const letters = useLetters();

  return (
    <SafeAreaProvider>
      <CitizenAuthProvider>
        {letters ? <CitizenShell /> : <View style={styles.wait} />}
      </CitizenAuthProvider>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  wait: { flex: 1, backgroundColor: Platform.OS === "web" ? color.room : color.yellow },
  app: { flex: 1, backgroundColor: color.tint },
  beside: { flexDirection: "row-reverse" },
  both: { flexDirection: "row-reverse" },
  sideHead: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 12, padding: 20, paddingBottom: 12 },
  canvas: { flex: 1, overflow: "hidden" },
  fill: { flex: 1 },
  hidden: { display: "none" },
  plate: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 6, minHeight: 68, paddingHorizontal: 12 },
  name: { justifyContent: "center" },
  middle: { flex: 1, alignItems: "center" },
  tabs: { flexDirection: "row", maxWidth: "100%", padding: 4, borderRadius: 28, backgroundColor: color.ink },
  gold: { position: "absolute", top: 4, bottom: 4, left: 0, borderRadius: 24, backgroundColor: color.yellow },
  tab: { flexShrink: 1, flexDirection: "row", alignItems: "center", justifyContent: "center", gap: 6, minHeight: 48, paddingHorizontal: 9, borderRadius: 24 },
  tabText: { flexShrink: 1, fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "700", color: color.onPaint },
  tabTextOn: { color: color.ink },
  turnsOn: { backgroundColor: color.ink, color: color.onPaint },
  turns: { minWidth: 24, borderRadius: 12, overflow: "hidden", textAlign: "center", backgroundColor: color.yellow, fontFamily: bodyFont, fontSize: 15, lineHeight: 24, fontWeight: "700", color: color.ink },
  menuButton: { ...pane, width: 48, height: 48, borderRadius: 24, alignItems: "center", justifyContent: "center" },
  banner: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 12, paddingBottom: 8 },
  shade: { ...StyleSheet.absoluteFill, backgroundColor: "rgba(8, 32, 24, 0.6)" },
  sheet: { position: "absolute", left: 0, right: 0, bottom: 0, maxWidth: 480, marginHorizontal: "auto", backgroundColor: color.surface, borderTopLeftRadius: round.pane, borderTopRightRadius: round.pane, boxShadow: floating, padding: 20, paddingTop: 24, gap: 12 },
});
