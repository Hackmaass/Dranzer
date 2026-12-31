import { StatusBar } from "expo-status-bar";
import React, { useCallback, useEffect, useState } from "react";
import { KeyboardAvoidingView, Platform, StyleSheet, useWindowDimensions, View } from "react-native";
import { SafeAreaProvider, SafeAreaView, useSafeAreaInsets } from "react-native-safe-area-context";
import { citizenApi, watchConnection, type CategoryItem, type OpenQuestion } from "./src/api/client";
import { useChat } from "./src/chat/useChat";
import { BackButton, useBack } from "./src/components/Back";
import { Brand } from "./src/components/Brand";
import { BottomNav, type Place } from "./src/components/BottomNav";
import { useKeyboardOpen } from "./src/components/useKeyboardOpen";
import { Arrive } from "./src/components/motion";
import { Notice } from "./src/components/ui";
import { CitizenAuthProvider, useCitizenAuth } from "./src/context/CitizenAuthContext";
import { readLanguage, writeLanguage } from "./src/context/sessionStore";
import { deviceLanguage, districtName, setDistrict, TRANSLATIONS, type AppLanguage } from "./src/i18n/translations";
import { ChatScreen } from "./src/screens/ChatScreen";
import { MyTicketsScreen } from "./src/screens/MyTicketsScreen";
import { ProfileScreen } from "./src/screens/ProfileScreen";
import { SchemesScreen } from "./src/screens/SchemesScreen";
import { StartScreen } from "./src/screens/StartScreen";
import { takeWantList } from "./src/destination";
import { useAbout } from "./src/schemes/useAbout";
import { SCHEME_WORDS } from "./src/schemes/words";
import { useLetters } from "./src/letters";
import { color, Inside, WIDE } from "./src/theme";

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

type PageName = "chat" | "list" | "schemes" | "profile";

/** Four places under the thumb. The chat stays as it was while another one is open. */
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
  const [startsWithList] = useState(takeWantList); // "Track my complaint" on the front page.
  const w = SCHEME_WORDS[language];
  const [page, setPage] = useState<PageName>(startsWithList ? "list" : "chat");
  const list = page === "list";
  const setList = (open: boolean) => setPage(open ? "list" : "chat");
  const about = useAbout();
  const typing = useKeyboardOpen();
  const { bottom } = useSafeAreaInsets();
  const [selected, setSelected] = useState<string | null>(null);
  const [fromChat, setFromChat] = useState(false); // Where the open complaint was opened. Back returns there.
  const [top, setTop] = useState(0); // How far below the top of the screen the chat begins. The keyboard is measured from there.
  const { width } = useWindowDimensions();
  const wide = width >= WIDE; // The list stands beside the chat, and an open complaint in the place of the chat.
  const beside = page === "schemes" || page === "profile"; // They take the place of the chat, also on a wide screen.
  const chatOpen = !beside && (wide ? !selected : !list);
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

  const places: Place[] = [
    { id: "chat", icon: "chat", label: t.chatTab, spoken: page === "chat" && !selected ? t.chatTab : t.backToChat },
    ...(wide ? [] : [{ id: "list", icon: "list" as const, label: w.listShort, spoken: t.listTab, count: turns, countSays: t.yourTurn }]),
    { id: "schemes", icon: "scheme", label: w.tab, spoken: w.title },
    { id: "profile", icon: "person", label: w.profileTab, spoken: w.profile },
  ];
  const go = (id: string) => {
    setSelected(null);
    setPage(id as PageName);
  };

  /** From a complaint to where it was opened, from the list to the chat. In the chat the phone's Back key leaves the app. */
  const goBack = () => {
    if (!selected || fromChat) setList(false);
    setSelected(null);
  };
  useBack(!beside && (wide ? selected !== null : list), goBack);

  return (
    <Inside.Provider value>
    <SafeAreaView edges={wide ? undefined : ["top", "left", "right"]} style={styles.app}>
      <StatusBar style="dark" />
      {wide || beside || (list && !selected) ? null : (
        <View style={styles.plate}>
          {selected ? (
            <BackButton label={t.back} onPress={goBack} />
          ) : (
            <View role="heading" aria-level={1}>
              <Brand language={language} place={districtName(language)} />
            </View>
          )}
        </View>
      )}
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
              active={chatOpen}
              language={language}
              categories={categories}
              onOpenCase={(id) => {
                setFromChat(true);
                setSelected(id);
                setList(!wide);
              }}
            />
          </View>
          <View style={[styles.fill, page !== "schemes" && styles.hidden]}>
            <SchemesScreen onLeave={() => setPage("chat")} active={page === "schemes"} language={language} store={about} />
          </View>
          {page === "profile" ? (
            <ProfileScreen onLeave={() => setPage("chat")} language={language} onChangeLanguage={onChangeLanguage} store={about} unsent={chat.outgoing.length > 0} onErase={chat.erase} />
          ) : null}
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
                  setPage(wide ? "chat" : "list");
                  setSelected(id);
                  setFromChat(false);
                }}
                onBack={goBack}
                onNew={wide ? undefined : () => setList(false)}
                column={
                  wide ? (
                    <>
                      <View style={styles.sideHead}>
                        <Brand onDark language={language} place={districtName(language)} />
                      </View>
                      <BottomNav column places={places} open={page === "list" ? "chat" : page} onOpen={go} />
                    </>
                  ) : undefined
                }
              />
            </Arrive>
          ) : null}
        </KeyboardAvoidingView>
      </View>
      {wide || typing ? null : <BottomNav places={places} open={page} onOpen={go} bottom={bottom} />}
    </SafeAreaView>
    </Inside.Provider>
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
  plate: { flexDirection: "row", alignItems: "center", minHeight: 64, paddingHorizontal: 16 },
  banner: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 16, paddingVertical: 8 },
});
