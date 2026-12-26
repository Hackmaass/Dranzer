import { StatusBar } from "expo-status-bar";
import React, { useCallback, useEffect, useState } from "react";
import { Image, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, useWindowDimensions, View } from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { ApiError, citizenApi, watchConnection, type CategoryItem, type CitizenGrievance } from "./src/api/client";
import { LanguageSelector } from "./src/components/LanguageSelector";
import { Button, Notice } from "./src/components/ui";
import { CitizenAuthProvider, useCitizenAuth } from "./src/context/CitizenAuthContext";
import { readLanguage, writeLanguage } from "./src/context/sessionStore";
import { deviceLanguage, districtName, errorText, setDistrict, TRANSLATIONS, type AppLanguage } from "./src/i18n/translations";
import { ChatIntakeScreen } from "./src/screens/ChatIntakeScreen";
import { MyTicketsScreen } from "./src/screens/MyTicketsScreen";
import { bodyFont, color, headingFont, ui } from "./src/theme";

type Tab = "submit" | "tickets";

function CitizenShell() {
  const { ready, baseUrl, token, sessionId, signOut } = useCitizenAuth();
  const wide = useWindowDimensions().width >= 900;
  const [language, setLanguage] = useState<AppLanguage>(deviceLanguage);
  const [languageReady, setLanguageReady] = useState(false);
  const [tab, setTab] = useState<Tab>("submit");
  const [selected, setSelected] = useState<CitizenGrievance | null>(null);
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [offline, setOffline] = useState(false);
  const t = TRANSLATIONS[language];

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

  useEffect(() => {
    if (!token) {
      setTab("submit");
      setSelected(null);
    }
  }, [token]);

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

  if (!token) {
    return <SignIn language={language} onChangeLanguage={chooseLanguage} offline={offline} wide={wide} />;
  }

  const tabs = (["submit", "tickets"] as const).map((id) => {
    const active = tab === id;
    return (
      <Pressable
        key={id}
        accessibilityRole="tab"
        accessibilityState={{ selected: active }}
        aria-selected={active}
        onPress={() => {
          if (id === "tickets" && active) setSelected(null);
          setTab(id);
        }}
        style={[styles.tab, active && (wide ? styles.tabActiveWide : styles.tabActive)]}
      >
        <Text style={[styles.tabText, wide && { color: "#D5E5DB" }, active && (wide ? styles.tabTextActiveWide : styles.tabTextActive)]}>
          {id === "submit" ? t.newTab : t.listTab}
        </Text>
      </Pressable>
    );
  });

  return (
    <SafeAreaView style={styles.green} edges={["top", "left", "right"]}>
      <StatusBar style="light" />
      <View style={styles.header}>
        <Brand place={districtName(language)} />
        {wide ? (
          <View accessibilityRole="tablist" style={styles.tabsWide}>
            {tabs}
          </View>
        ) : null}
        <Pressable accessibilityRole="button" onPress={signOut} style={styles.logOut}>
          <Text style={styles.logOutText}>{t.logOut}</Text>
        </Pressable>
      </View>
      <View style={styles.canvas}>
        <View style={styles.languageBar}>
          <LanguageSelector value={language} onChange={chooseLanguage} />
          {offline ? <Notice tone="attention">{t.offlineBanner}</Notice> : null}
        </View>
        {/* Both pages stay mounted, so a half-written complaint survives a tab change. */}
        <View style={[styles.fill, tab !== "submit" && styles.hidden]}>
          <ChatIntakeScreen
            key={`intake-${sessionId}`}
            active={tab === "submit"}
            language={language}
            categories={categories}
            onSubmitted={() => {}}
            onOpenTicket={(ticket) => {
              setSelected(ticket);
              setTab("tickets");
            }}
          />
        </View>
        <View style={[styles.fill, tab !== "tickets" && styles.hidden]}>
          <MyTicketsScreen
            key={`tickets-${sessionId}`}
            active={tab === "tickets"}
            language={language}
            categories={categories}
            selected={selected}
            onSelect={setSelected}
            onNew={() => setTab("submit")}
          />
        </View>
      </View>
      {!wide ? (
        <SafeAreaView edges={["bottom"]} style={styles.tabBar}>
          <View accessibilityRole="tablist" style={styles.tabs}>
            {tabs}
          </View>
        </SafeAreaView>
      ) : null}
    </SafeAreaView>
  );
}

function Brand({ place }: { place: string }) {
  return (
    <View style={styles.brand}>
      <Image source={require("./assets/mark.png")} style={styles.logo} />
      <View>
        <Text style={styles.brandName}>Nivaran</Text>
        <Text style={styles.brandPlace}>{place}</Text>
      </View>
    </View>
  );
}

function SignIn({
  language,
  onChangeLanguage,
  offline,
  wide,
}: {
  language: AppLanguage;
  onChangeLanguage: (language: AppLanguage) => void;
  offline: boolean;
  wide: boolean;
}) {
  const auth = useCitizenAuth();
  const t = TRANSLATIONS[language];
  const [phone, setPhone] = useState("");
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const pending = auth.otpPendingPhone;
  const { error, clearError } = auth;

  // Once the server answers again, "No connection" is no longer true.
  useEffect(() => {
    if (!offline && error instanceof ApiError && error.kind === "offline") clearError();
    // Only when the connection returns, not when the error first appears.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offline]);

  const submit = () => {
    if (pending) void auth.verifyOtp(pending, code, name);
    else void auth.requestOtp(phone);
  };

  return (
    <SafeAreaView style={styles.green}>
      <StatusBar style="light" />
      <ScrollView
        style={styles.canvas}
        contentContainerStyle={[styles.signIn, wide && styles.signInWide]}
        keyboardShouldPersistTaps="handled"
        automaticallyAdjustKeyboardInsets
      >
        <View style={[styles.welcome, wide && styles.welcomeWide]}>
          <Brand place={districtName(language)} />
          <Text style={[styles.tagline, wide && styles.taglineWide]}>{t.tagline}</Text>
        </View>
        <View style={[styles.form, wide && styles.formWide]}>
          <LanguageSelector value={language} onChange={onChangeLanguage} />
          <Text accessibilityRole="header" style={ui.h1}>
            {t.signInTitle}
          </Text>
          {offline ? <Notice tone="attention">{t.offlineBanner}</Notice> : null}
          {pending ? (
            <View>
              <Text style={ui.label}>
                {t.codeSent} {pending}
              </Text>
              <TextInput
                accessibilityLabel={t.code}
                autoFocus
                autoComplete="one-time-code"
                inputMode="numeric"
                maxLength={8}
                value={code}
                onChangeText={setCode}
                onSubmitEditing={submit}
                style={[ui.input, styles.code]}
              />
              <View style={styles.links}>
                <Button
                  kind="quiet"
                  label={t.changeNumber}
                  disabled={auth.loading}
                  onPress={() => {
                    setCode("");
                    auth.resetOtpFlow();
                  }}
                />
                <Button
                  kind="quiet"
                  label={t.resend}
                  disabled={auth.loading}
                  onPress={() => void auth.requestOtp(pending)}
                />
              </View>
            </View>
          ) : (
            <>
              <View>
                <Text style={ui.label}>{t.mobile}</Text>
                <TextInput
                  accessibilityLabel={t.mobile}
                  autoComplete="tel"
                  inputMode="tel"
                  value={phone}
                  onChangeText={setPhone}
                  onSubmitEditing={submit}
                  placeholder="98765 43210"
                  placeholderTextColor={color.muted}
                  style={ui.input}
                />
              </View>
              <View>
                <Text style={ui.label}>{t.name}</Text>
                <TextInput
                  accessibilityLabel={t.name}
                  autoComplete="name"
                  value={name}
                  onChangeText={setName}
                  maxLength={80}
                  style={ui.input}
                />
              </View>
            </>
          )}
          {error ? <Notice tone="attention">{errorText(error, language)}</Notice> : null}
          <Button
            kind="primary"
            label={auth.loading ? t.wait : pending ? t.signIn : t.sendCode}
            busy={auth.loading}
            disabled={pending ? code.trim().length < 4 : phone.replace(/\D/g, "").length < 10}
            onPress={submit}
          />
          <View style={styles.or}>
            <Button label={t.anonymous} disabled={auth.loading} onPress={() => void auth.signInAnonymous()} />
            <Text style={ui.small}>{t.anonymousNote}</Text>
          </View>
          {offline || __DEV__ ? (
            <View>
              <Text style={ui.small}>{t.serverAddress}</Text>
              <TextInput
                accessibilityLabel={t.serverAddress}
                autoCapitalize="none"
                autoCorrect={false}
                value={auth.baseUrl}
                onChangeText={auth.setBaseUrl}
                style={ui.input}
              />
            </View>
          ) : null}
        </View>
      </ScrollView>
    </SafeAreaView>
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
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 16,
    paddingHorizontal: 16,
    paddingVertical: 12,
  },
  brand: { flexDirection: "row", alignItems: "center", gap: 12 },
  logo: { width: 40, height: 40, borderRadius: 8 },
  brandName: { fontFamily: headingFont, fontSize: 20, lineHeight: 26, fontWeight: "600", color: "#FFFFFF" },
  brandPlace: { fontFamily: bodyFont, fontSize: 14, lineHeight: 22, color: "#D5E5DB" },
  logOut: { minHeight: 48, paddingHorizontal: 8, justifyContent: "center" },
  logOutText: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "600", color: "#FFFFFF" },
  languageBar: { width: "100%", maxWidth: 640, alignSelf: "center", paddingHorizontal: 16, paddingTop: 16, gap: 8 },
  tabBar: { backgroundColor: color.surface, borderTopWidth: 1, borderTopColor: color.line },
  tabs: { flexDirection: "row" },
  tabsWide: { flexDirection: "row", gap: 8 },
  tab: { flexGrow: 1, minHeight: 56, paddingHorizontal: 16, alignItems: "center", justifyContent: "center", borderTopWidth: 3, borderTopColor: "transparent" },
  tabActive: { borderTopColor: color.brand },
  tabActiveWide: { backgroundColor: "#FFFFFF", borderRadius: 8, borderTopColor: "#FFFFFF" },
  tabText: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, fontWeight: "500", color: color.muted, textAlign: "center" },
  tabTextActive: { color: color.brand, fontWeight: "600" },
  tabTextActiveWide: { color: color.brandDark, fontWeight: "600" },
  signIn: { flexGrow: 1 },
  signInWide: { flexDirection: "row" },
  welcome: { backgroundColor: color.brandDark, padding: 24, paddingBottom: 32, gap: 16 },
  welcomeWide: { flex: 1, justifyContent: "center", padding: 64, gap: 32 },
  tagline: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, color: "#FFFFFF", maxWidth: 480 },
  taglineWide: { fontFamily: headingFont, fontSize: 28, lineHeight: 42 },
  form: { width: "100%", maxWidth: 512, alignSelf: "center", padding: 24, gap: 24 },
  formWide: { flex: 1, justifyContent: "center", maxWidth: 560 },
  code: { fontSize: 20, letterSpacing: 4 },
  links: { flexDirection: "row", justifyContent: "space-between", marginTop: 8 },
  or: { gap: 8 },
});
