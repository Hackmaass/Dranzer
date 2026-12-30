import React, { useCallback, useEffect, useRef, useState } from "react";
import { Linking, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { citizenApi, type Scheme, type SchemeFit, type SchemeList } from "../api/client";
import { useReader } from "../chat/useTalk";
import { BackButton, useBack } from "../components/Back";
import { Icon, type IconName } from "../components/Icon";
import { ListenButton } from "../components/ListenButton";
import { Band, KindRound } from "../components/Plate";
import { Button, Notice, Skeleton } from "../components/ui";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import { errorText, formatDate, TRANSLATIONS, type AppLanguage } from "../i18n/translations";
import { Helper, type Turn } from "../schemes/Helper";
import { Question } from "../schemes/Questions";
import { FitTag, SchemeRow } from "../schemes/SchemeRow";
import type { AboutStore } from "../schemes/useAbout";
import { QUESTIONS, SCHEME_WORDS } from "../schemes/words";
import { bodyFont, color, pane, round, tall, ui } from "../theme";

const GROUPS = ["farming", "work", "home", "health", "pension", "study"] as const;
type View_ = { name: "list" } | { name: "quiz"; at: number } | { name: "scheme"; id: string; from: View_ } | { name: "helper"; topic: string | null; from: View_ };
const LIST: View_ = { name: "list" };

export function SchemesScreen({ active, language, store, onLeave }: { active: boolean; /** The phone's Back key on the first page. */ onLeave: () => void; language: AppLanguage; store: AboutStore }) {
  const t = TRANSLATIONS[language];
  const w = SCHEME_WORDS[language];
  const { baseUrl, getActiveToken } = useCitizenAuth();
  const [data, setData] = useState<SchemeList | null>(null);
  const [fits, setFits] = useState<Map<string, SchemeFit>>(new Map());
  const [error, setError] = useState<unknown>(null);
  const [view, setView] = useState<View_>(LIST);
  const [words, setWords] = useState("");
  const [group, setGroup] = useState<(typeof GROUPS)[number] | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const reader = useReader(language);
  const { about } = store;
  const answered = QUESTIONS.filter((field) => about[field] !== undefined).length;

  const load = useCallback(async () => {
    setError(null);
    try {
      setData(await citizenApi.getSchemes(baseUrl));
    } catch (err) {
      setError(err);
    }
  }, [baseUrl]);
  useEffect(() => {
    if (active && !data) void load();
  }, [active, data, load]);

  // The newest answers win, also when an older request comes back later.
  const round_ = useRef(0);
  useEffect(() => {
    const mine = ++round_.current;
    const token = getActiveToken();
    if (!active || !token) return;
    if (!answered) return setFits(new Map());
    citizenApi
      .matchSchemes(baseUrl, token, about)
      .then(({ results }) => mine === round_.current && setFits(new Map(results.map((one) => [one.id, one]))))
      .catch(() => undefined); // The list is useful without it.
  }, [active, about, answered, baseUrl, getActiveToken]);

  const { stop } = reader;
  useEffect(() => stop, [view, active, stop]);

  const back = () => setView(view.name === "scheme" || view.name === "helper" ? view.from : view.name === "quiz" && view.at > 0 ? { name: "quiz", at: view.at - 1 } : LIST);
  useBack(active, view.name === "list" ? onLeave : back);
  const open = (id: string) => setView({ name: "scheme", id, from: view });
  const top = (title: string) => (
    <View style={styles.top}>
      <BackButton label={t.back} onPress={back} />
      <Text accessibilityRole="header" numberOfLines={2} style={[ui.h2, styles.fill]}>{title}</Text>
    </View>
  );

  if (view.name === "helper") {
    return (
      <View style={styles.fill}>
        {top(w.helper)}
        <Helper language={language} w={w} store={store} schemes={data?.schemes ?? []} topic={data?.schemes.find((one) => one.id === view.topic) ?? null} turns={turns} setTurns={setTurns} active={active} onOpen={open} />
      </View>
    );
  }

  if (view.name === "quiz") {
    const field = QUESTIONS[view.at];
    const on = () => (view.at + 1 < QUESTIONS.length ? setView({ name: "quiz", at: view.at + 1 }) : setView(LIST));
    return (
      <View style={styles.fill}>
        {top(w.findTitle)}
        <ScrollView contentContainerStyle={styles.page} keyboardShouldPersistTaps="handled">
          <View accessibilityLabel={`${view.at + 1} / ${QUESTIONS.length}`} style={styles.steps}>
            {QUESTIONS.map((one, i) => <View key={one} style={[styles.step, i <= view.at && styles.stepDone]} />)}
          </View>
          <View style={styles.card}>
            <Question
              key={field}
              field={field}
              about={about}
              w={w}
              onSkip={() => {
                store.saveAbout({ ...about, [field]: undefined });
                on();
              }}
              onAnswer={(next) => {
                store.saveAbout(next);
                on();
              }}
            />
          </View>
          {answered && view.at > 1 ? <Button label={w.done} onPress={() => setView(LIST)} /> : null}
          <Text style={ui.small}>{SCHEME_WORDS[language].facts[0]}</Text>
        </ScrollView>
      </View>
    );
  }

  if (view.name === "scheme") {
    const scheme = data?.schemes.find((one) => one.id === view.id);
    if (!scheme) return top(w.title);
    const fit = fits.get(scheme.id);
    const parts = [[w.gives, scheme.gives], [w.who, scheme.who], [w.how, scheme.how]] as const;
    return (
      <View style={styles.fill}>
        {top(scheme.name[language])}
        <ScrollView contentContainerStyle={styles.page}>
          {scheme.changed_at ? <Notice tone="attention">{w.pageChanged}</Notice> : null}
          <View style={[styles.card, styles.parts]}>
            <View style={styles.beside}>
              <KindRound icon={scheme.icon as IconName} />
              {fit ? <FitTag fit={fit.fit} w={w} /> : null}
              <View style={styles.push}><ListenButton on={reader.reading === scheme.id} onPress={() => void reader.read(scheme.id, `${scheme.name[language]}. ${parts.map(([, text]) => text[language]).join(" ")}`)} t={t} /></View>
            </View>
            {parts.map(([name, text], i) => (
              <View key={name} style={styles.part}>
                <Text accessibilityRole="header" style={styles.partName}>{name}</Text>
                <Text style={i ? ui.body : styles.lead}>{text[language]}</Text>
              </View>
            ))}
          </View>
          <View style={styles.buttons}>
            <Button kind="primary" label={w.official} onPress={() => void Linking.openURL(scheme.apply_url)} />
            <Button label={w.askThis} onPress={() => { setTurns([]); setView({ name: "helper", topic: scheme.id, from: view }); }} />
          </View>
          <View>
            <Text style={ui.small}>{w.office}</Text>
            <Text style={ui.small}>{`${w.checked} ${formatDate(data!.checked_on, language)}.`}</Text>
            {scheme.source_url !== scheme.apply_url ? <Button kind="quiet" label={w.source} onPress={() => void Linking.openURL(scheme.source_url)} style={styles.start} /> : null}
          </View>
          {reader.silent ? <Notice tone="attention">{t.noVoice}</Notice> : null}
        </ScrollView>
      </View>
    );
  }

  const wanted = words.trim().toLowerCase();
  const shown = (data?.schemes ?? []).filter(
    (one) => (!group || one.group === group) && (!wanted || [one.name, one.gives, one.who].some((part) => Object.values(part).some((text) => text.toLowerCase().includes(wanted))) || w[one.group].toLowerCase().includes(wanted))
  );
  const fitting = shown.filter((one) => fits.get(one.id)?.fit === "likely");
  const order = { likely: 0, ask: 1, no: 2 };
  const others = shown.filter((one) => !fitting.includes(one)).sort((a, b) => order[fits.get(a.id)?.fit ?? "ask"] - order[fits.get(b.id)?.fit ?? "ask"]);
  const likely = [...fits.values()].filter((one) => one.fit === "likely").length;
  const rows = (some: Scheme[]) => (
    <View style={styles.list}>
      {some.map((one, i) => <SchemeRow key={one.id} first={!i} scheme={one} fit={fits.get(one.id)?.fit} language={language} w={w} onPress={() => open(one.id)} />)}
    </View>
  );

  return (
    <ScrollView style={styles.fill} contentContainerStyle={[styles.page, styles.first]} keyboardShouldPersistTaps="handled">
      <Text accessibilityRole="header" style={[ui.h1, tall(40)]}>{w.title}</Text>
      <Band turn width={720}>
        <View>
          <Text style={ui.h2}>{likely ? `${likely} ${likely === 1 ? w.mayFitOne : w.mayFit}` : w.findTitle}</Text>
          {answered ? null : <Text style={ui.body}>{w.findText}</Text>}
        </View>
        <View style={styles.two}>
          <Button kind="primary" label={answered ? w.change : w.start} onPress={() => setView({ name: "quiz", at: 0 })} style={styles.half} />
          <Button label={w.askHelper} onPress={() => { setTurns([]); setView({ name: "helper", topic: null, from: LIST }); }} style={[styles.half, styles.onGold]} />
        </View>
      </Band>

      <View style={styles.finder}>
        <View>
          <TextInput accessibilityLabel={w.search} value={words} onChangeText={setWords} placeholder={w.search} placeholderTextColor={color.muted} style={[ui.input, styles.search]} />
          <View style={styles.glass}><Icon name="search" size={20} tint={color.muted} /></View>
          {words ? <Pressable accessibilityRole="button" accessibilityLabel={w.clear} onPress={() => setWords("")} style={styles.clear}><Icon name="close" size={20} tint={color.ink} /></Pressable> : null}
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.bleed} contentContainerStyle={styles.groups}>
          {[null, ...GROUPS].map((one) => (
            <Pressable key={one ?? "all"} accessibilityRole="button" aria-pressed={group === one} onPress={() => setGroup(one)} style={[styles.group, group === one && styles.groupOn]}>
              <Text style={[styles.groupText, group === one && { color: color.onPaint }]}>{one ? w[one] : w.all}</Text>
            </Pressable>
          ))}
        </ScrollView>
      </View>

      {error ? (
        <View style={styles.buttons}>
          <Notice tone="attention">{errorText(error, language)}</Notice>
          <Button label={t.retry} onPress={() => void load()} />
        </View>
      ) : null}
      {!data && !error ? <View accessibilityLabel={t.updating} style={styles.buttons}>{[0, 1, 2, 3].map((n) => <Skeleton key={n} height={84} />)}</View> : null}
      {data && !shown.length ? <Text style={ui.body}>{w.nothing}</Text> : null}
      {fitting.length ? <View style={styles.section}><Text accessibilityRole="header" style={ui.h2}>{w.fitting}</Text>{rows(fitting)}</View> : null}
      {others.length ? <View style={styles.section}>{fitting.length ? <Text accessibilityRole="header" style={ui.h2}>{w.others}</Text> : null}{rows(others)}</View> : null}
      {data?.new.length && !wanted && !group ? (
        <View style={styles.section}>
          <Text accessibilityRole="header" style={ui.h2}>{w.newOnes}</Text>
          <View style={styles.list}>
            {data.new.map((one, i) => (
              <Pressable key={one.url} accessibilityRole="link" onPress={() => void Linking.openURL(one.url)} style={[styles.fresh, i > 0 && styles.line]}>
                <Text style={[ui.strong, styles.fill]}>{one.title}</Text>
                <Icon name="link" size={20} tint={color.muted} />
              </Pressable>
            ))}
          </View>
        </View>
      ) : null}
      {data ? (
        <View>
          <Text style={ui.small}>{w.office}</Text>
          <Text style={ui.small}>{`${data.read_at ? w.readAt : w.checked} ${formatDate(data.read_at ?? data.checked_on, language)}.`}</Text>
        </View>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  page: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 16, paddingBottom: 32, gap: 16 },
  first: { paddingTop: 12 },
  top: { width: "100%", maxWidth: 720, alignSelf: "center", flexDirection: "row", alignItems: "center", gap: 12, minHeight: 64, paddingHorizontal: 16, paddingVertical: 8 },
  two: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  /** On a phone one below the other: side by side the Marathi words broke into three lines. */
  half: { flexGrow: 1, flexBasis: 240 },
  onGold: { backgroundColor: "transparent", borderColor: color.ink },
  finder: { gap: 8, marginTop: 8 },
  search: { borderRadius: 26, paddingLeft: 46, paddingRight: 48, outlineColor: color.paint },
  glass: { position: "absolute", left: 16, top: 16, pointerEvents: "none" },
  clear: { position: "absolute", right: 2, top: 2, width: 48, height: 48, alignItems: "center", justifyContent: "center" },
  /** The row runs to the edge of the screen, so that a cut word shows that there is more. */
  bleed: { marginHorizontal: -16, flexGrow: 0 },
  groups: { gap: 8, paddingHorizontal: 16 },
  group: { minHeight: 44, justifyContent: "center", paddingHorizontal: 16, borderRadius: 22, backgroundColor: color.surface },
  groupOn: { backgroundColor: color.ink },
  groupText: { fontFamily: bodyFont, fontSize: 16, lineHeight: 24, fontWeight: "600", color: color.ink },
  section: { gap: 8, marginTop: 8 },
  list: { ...pane, overflow: "hidden" },
  line: { borderTopWidth: 1, borderTopColor: color.line },
  fresh: { flexDirection: "row", alignItems: "center", gap: 12, minHeight: 56, paddingHorizontal: 16, paddingVertical: 12 },
  card: { ...pane, padding: 16 },
  parts: { gap: 20 },
  part: { gap: 2 },
  partName: { fontFamily: bodyFont, fontSize: 15, lineHeight: 23, fontWeight: "700", color: color.paint },
  lead: { fontFamily: bodyFont, fontSize: 19, lineHeight: 29, fontWeight: "600", color: color.ink },
  beside: { flexDirection: "row", alignItems: "center", gap: 12 },
  push: { marginLeft: "auto" },
  buttons: { gap: 8 },
  start: { alignSelf: "flex-start" },
  steps: { flexDirection: "row", gap: 4, marginTop: 8 },
  step: { flex: 1, height: 6, borderRadius: 3, backgroundColor: color.line },
  stepDone: { backgroundColor: color.ink },
});
