import { StatusBar } from "expo-status-bar";
import React, { useCallback, useEffect, useRef, useState } from "react";
import { BackHandler, Keyboard, Platform, StyleSheet, Text, TextInput, View, type LayoutChangeEvent } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ApiError, type CategoryItem } from "../api/client";
import { LanguageSelector } from "../components/LanguageSelector";
import { Button, Notice } from "../components/ui";
import { useKeyboardOpen } from "../components/useKeyboardOpen";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import { errorText, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { FILLED, GUIDED } from "../guided";
import { Plain } from "../landing/Plain";
import { Landing as FrontPage } from "../vishnupuri/Landing";
import { Inside, color, ui } from "../theme";

const web = Platform.OS === "web" && !GUIDED;
const Landing = GUIDED ? Plain : FrontPage;

/** Language, name and number, or no number at all. A code is asked only when the server has sent one. */
export function StartScreen({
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
  const auth = useCitizenAuth();
  const t = TRANSLATIONS[language];
  const [phone, setPhone] = useState(FILLED.phone);
  const [name, setName] = useState(FILLED.name);
  const [code, setCode] = useState(FILLED.code);
  const pending = auth.otpPendingPhone;
  const typing = useKeyboardOpen(); // Then the hints make room for the fields and both buttons.
  const { error, clearError, resetOtpFlow } = auth;
  const phoneField = useRef<React.ComponentRef<typeof TextInput>>(null);
  const [field, setField] = useState<"name" | "phone" | "code">("name");
  const [places, setPlaces] = useState({ name: 0, phone: 0, code: 0 });
  const stands = (which: keyof typeof places) => (event: LayoutChangeEvent) => {
    const { y } = event.nativeEvent.layout;
    setPlaces((all) => (all[which] === y ? all : { ...all, [which]: y }));
  };

  // The keyboard would cover the message.
  useEffect(() => {
    if (error && !web) Keyboard.dismiss();
  }, [error]);

  // Once the server answers again, "No connection" is no longer true.
  useEffect(() => {
    if (!offline && error instanceof ApiError && error.kind === "offline") clearError();
    // Only when the connection returns, not when the error first appears.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offline]);

  const changeNumber = useCallback(() => {
    setCode("");
    resetOtpFlow();
  }, [resetOtpFlow]);

  // The phone's Back button goes from the code to the number. Without this it closes the app.
  useEffect(() => {
    if (!pending) return;
    const back = BackHandler.addEventListener("hardwareBackPress", () => {
      changeNumber();
      return true;
    });
    return () => back.remove();
  }, [pending, changeNumber]);

  const ready = pending ? code.trim().length >= 4 : phone.replace(/\D/g, "").length >= 10;
  const submit = () => {
    if (!ready) return;
    if (pending) void auth.verifyOtp(pending, code, name);
    else void auth.start(phone, name);
  };

  return (
    <SafeAreaView edges={web ? undefined : ["top", "left", "right"]} style={styles.frame}>
      <StatusBar style={web ? "light" : "dark"} />
      <Landing language={language} onChangeLanguage={onChangeLanguage} categories={categories} typingAt={places[field]}>
        <Inside.Provider value>
        <View style={styles.form}>
          {web ? null : <LanguageSelector value={language} onChange={onChangeLanguage} />}
          {offline ? <Notice tone="attention">{t.offlineBanner}</Notice> : null}
          {pending ? (
            <View onLayout={stands("code")}>
              <Text style={[ui.label, styles.label]}>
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
                onFocus={() => setField("code")}
                onSubmitEditing={submit}
                style={[ui.input, styles.input, styles.code]}
              />
              <View style={styles.links}>
                <Button kind="quiet" label={t.changeNumber} disabled={auth.loading} onPress={changeNumber} />
                <Button
                  kind="quiet"
                  label={t.resend}
                  disabled={auth.loading}
                  onPress={() => {
                    setCode(""); // The old code no longer counts.
                    void auth.start(pending, name);
                  }}
                />
              </View>
            </View>
          ) : (
            <>
              <View onLayout={stands("name")}>
                <Text style={[ui.label, styles.label]}>{t.name}</Text>
                <TextInput
                  accessibilityLabel={t.name}
                  autoComplete="name"
                  value={name}
                  onChangeText={setName}
                  onFocus={() => setField("name")}
                  returnKeyType="next"
                  submitBehavior="submit"
                  onSubmitEditing={() => phoneField.current?.focus()}
                  maxLength={80}
                  style={[ui.input, styles.input]}
                />
              </View>
              <View onLayout={stands("phone")}>
                <Text style={[ui.label, styles.label]}>{t.mobile}</Text>
                <TextInput
                  ref={phoneField}
                  accessibilityLabel={t.mobile}
                  autoComplete="tel"
                  inputMode="tel"
                  value={phone}
                  onChangeText={setPhone}
                  onFocus={() => setField("phone")}
                  onSubmitEditing={submit}
                  placeholder="98765 43210"
                  placeholderTextColor={color.muted}
                  style={[ui.input, styles.input]}
                />
                {typing ? null : <Text style={[ui.small, styles.hint]}>{t.startHint}</Text>}
              </View>
            </>
          )}
          {error ? <Notice tone="attention">{errorText(error, language)}</Notice> : null}
          <Button kind="primary" label={auth.loading ? t.wait : t.go} busy={auth.loading} disabled={!ready} onPress={submit} />
          {/* A complaint without a number is protected, and then one office works on it alone. */}
          {GUIDED ? null : (
            <View style={styles.or}>
              <Button label={t.anonymous} disabled={auth.loading} onPress={() => void auth.signInAnonymous()} />
              {typing ? null : <Text style={ui.small}>{web ? `${t.anonymousNote} ${t.anonymousNoteComputer}` : t.anonymousNote}</Text>}
            </View>
          )}
          {__DEV__ && !web ? (
            <View>
              <Text style={ui.small}>{t.serverAddress}</Text>
              <TextInput
                accessibilityLabel={t.serverAddress}
                autoCapitalize="none"
                autoCorrect={false}
                value={auth.baseUrl}
                onChangeText={auth.setBaseUrl}
                style={[ui.input, styles.input]}
              />
            </View>
          ) : null}
        </View>
        </Inside.Provider>
      </Landing>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  frame: { flex: 1, backgroundColor: web ? color.room : color.yellow },
  form: { width: "100%", maxWidth: 512, alignSelf: "center", padding: web ? 20 : 16, paddingTop: web ? 20 : 12, gap: web ? 18 : 8 },
  input: { borderRadius: 26, paddingHorizontal: 20 },
  label: { marginBottom: web ? 6 : 2 },
  hint: { marginTop: web ? 8 : 4 },
  code: { fontSize: 20, letterSpacing: 4 },
  links: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", marginTop: web ? 8 : 4 },
  or: { gap: 8 },
});
