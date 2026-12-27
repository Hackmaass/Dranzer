import { StatusBar } from "expo-status-bar";
import React, { useEffect, useState } from "react";
import { ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";
import { ApiError } from "../api/client";
import { Brand } from "../components/Brand";
import { LanguageSelector } from "../components/LanguageSelector";
import { Button, Notice } from "../components/ui";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import { districtName, errorText, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { bodyFont, color, headingFont, ui } from "../theme";

/** Language, name and number, or no number at all. A code is asked only when the server has sent one. */
export function StartScreen({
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

  const ready = pending ? code.trim().length >= 4 : phone.replace(/\D/g, "").length >= 10;
  const submit = () => {
    if (!ready) return;
    if (pending) void auth.verifyOtp(pending, code, name);
    else void auth.start(phone, name);
  };

  return (
    <SafeAreaView style={styles.green}>
      <StatusBar style="light" />
      <ScrollView
        style={styles.canvas}
        contentContainerStyle={[styles.page, wide && styles.pageWide]}
        keyboardShouldPersistTaps="handled"
        automaticallyAdjustKeyboardInsets
      >
        <View style={[styles.welcome, wide && styles.welcomeWide]}>
          <Brand place={districtName(language)} />
          {wide ? <Text style={styles.tagline}>{t.tagline}</Text> : null}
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
                <Button kind="quiet" label={t.resend} disabled={auth.loading} onPress={() => void auth.start(pending, name)} />
              </View>
            </View>
          ) : (
            <>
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
                <Text style={[ui.small, { marginTop: 8 }]}>{t.startHint}</Text>
              </View>
            </>
          )}
          {error ? <Notice tone="attention">{errorText(error, language)}</Notice> : null}
          <Button kind="primary" label={auth.loading ? t.wait : t.go} busy={auth.loading} disabled={!ready} onPress={submit} />
          <View style={styles.or}>
            <Button label={t.anonymous} disabled={auth.loading} onPress={() => void auth.signInAnonymous()} />
            <Text style={ui.small}>{t.anonymousNote}</Text>
          </View>
          {__DEV__ ? (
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

const styles = StyleSheet.create({
  green: { flex: 1, backgroundColor: color.brandDark },
  canvas: { flex: 1, backgroundColor: color.canvas },
  page: { flexGrow: 1 },
  pageWide: { flexDirection: "row" },
  welcome: { backgroundColor: color.brandDark, padding: 16, gap: 16 },
  welcomeWide: { flex: 1, justifyContent: "center", padding: 64, gap: 32 },
  tagline: { fontFamily: headingFont ?? bodyFont, fontSize: 28, lineHeight: 42, color: "#FFFFFF", maxWidth: 480 },
  form: { width: "100%", maxWidth: 512, alignSelf: "center", padding: 24, gap: 24 },
  formWide: { flex: 1, justifyContent: "center", maxWidth: 560 },
  code: { fontSize: 20, letterSpacing: 4 },
  links: { flexDirection: "row", justifyContent: "space-between", marginTop: 8 },
  or: { gap: 8 },
});
