import { StatusBar } from "expo-status-bar";
import React, { useCallback, useEffect, useState } from "react";
import { BackHandler, Modal, Platform, Pressable, StyleSheet, Text, useWindowDimensions, View } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { citizenApi, watchConnection, type CategoryItem } from "./src/api/client";
import { useChat } from "./src/chat/useChat";
import { Brand } from "./src/components/Brand";
import { Icon } from "./src/components/Icon";
import { LanguageSelector } from "./src/components/LanguageSelector";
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
  const wide = useWindowDimensions().width >= 900;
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

  if (!ready || !languageReady) return <View style={styles.green} />;
  const shared = { language, onChangeLanguage: chooseLanguage, offline };
  return token ? (
    <Home key={sessionId} {...shared} categories={categories} />
  ) : (
    <StartScreen {...shared} wide={wide} />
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
  const roomy = useWindowDimensions().width >= 420;
  const chat = useChat(language, !list, offline);

  useEffect(() => {
    if (!list || selected) return;
    const back = BackHandler.addEventListener("hardwareBackPress", () => {
      setList(false);
      return true;
    });
    return () => back.remove();
  }, [list, selected]);

  return (
    <SafeAreaView style={styles.green}>
      <StatusBar style="light" />
      <View style={styles.header}>
        <Brand place={roomy || language !== "en" ? districtName(language) : ""} />
        <View style={styles.headerRight}>
          <Pressable
            accessibilityRole="button"
            onPress={() => {
              setSelected(null);
              setList(!list);
            }}
            style={styles.listButton}
          >
            <Text style={styles.listText}>{list ? t.backToChat : t.listTab}</Text>
          </Pressable>
          <Pressable accessibilityRole="button" accessibilityLabel={t.more} onPress={() => setMenu(true)} style={styles.menuButton}>
            <Icon name="menu" tint="#FFFFFF" />
          </Pressable>
        </View>
      </View>
      <View style={styles.canvas}>
        {offline ? (
          <View style={styles.banner}>
            <Notice tone="attention">{t.offlineBanner}</Notice>
          </View>
        ) : null}
        <View style={[styles.fill, list && styles.hidden]}>
          <ChatScreen
            chat={chat}
            active={!list && !menu}
            language={language}
            onOpenCase={(id) => {
              setSelected(id);
              setList(true);
            }}
          />
        </View>
        {list ? (
          <MyTicketsScreen
            active
            language={language}
            categories={categories}
            selected={selected}
            onSelect={setSelected}
            onNew={() => setList(false)}
          />
        ) : null}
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
      <View style={styles.sheet}>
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
      </View>
    </Modal>
  );
}

const WEB_FONTS: Array<[string, string, string]> = [
  ["Outfit", "outfit-latin.woff2", "U+0000-00FF"],
  ["Plus Jakarta Sans", "plus-jakarta-sans-latin.woff2", "U+0000-00FF, U+2010-2026"],
  ["Noto Sans Devanagari", "noto-sans-devanagari.woff2", "U+0900-097F, U+200C-200D, U+25CC, U+A8E0-A8FF"],
];

export default function App() {
  useEffect(() => {
    if (Platform.OS !== "web" || typeof FontFace === "undefined") return;
    for (const [family, file, unicodeRange] of WEB_FONTS) {
      const face = new FontFace(family, `url(/fonts/${file})`, { weight: "400 800", unicodeRange });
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
  green: { flex: 1, backgroundColor: color.brandDark },
  canvas: { flex: 1, backgroundColor: color.canvas },
  fill: { flex: 1 },
  hidden: { display: "none" },
  header: { flexDirection: "row", alignItems: "center", justifyContent: "space-between", gap: 8, paddingLeft: 16, paddingRight: 8, paddingVertical: 12 },
  headerRight: { flexDirection: "row", alignItems: "center", gap: 4 },
  listButton: { minHeight: 48, paddingHorizontal: 12, justifyContent: "center", borderRadius: 8, borderWidth: 1, borderColor: color.brandLine },
  listText: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "600", color: "#FFFFFF" },
  menuButton: { width: 48, height: 48, alignItems: "center", justifyContent: "center" },
  banner: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 16, paddingTop: 16 },
  shade: { ...StyleSheet.absoluteFill, backgroundColor: "rgba(10, 64, 41, 0.5)" },
  sheet: { position: "absolute", left: 0, right: 0, bottom: 0, width: "100%", maxWidth: 720, marginHorizontal: "auto", backgroundColor: color.surface, borderTopLeftRadius: 16, borderTopRightRadius: 16, padding: 16, paddingBottom: 32, gap: 12 },
});
