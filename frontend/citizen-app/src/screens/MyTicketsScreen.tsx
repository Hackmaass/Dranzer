import React, { useCallback, useEffect, useState } from "react";
import { BackHandler, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { citizenApi, type CategoryItem, type CitizenGrievance, type OpenQuestion } from "../api/client";
import { Icon } from "../components/Icon";
import { Stone, Way } from "../components/Milestone";
import { KindIcon } from "../components/Plate";
import { Button, Notice, ReminderNote, Skeleton } from "../components/ui";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import {
  categoryName,
  errorText,
  formatDate,
  stageOf,
  stageText,
  talukaName,
  TRANSLATIONS,
  type AppLanguage,
  type Stage,
} from "../i18n/translations";
import { bodyFont, color, state, ui } from "../theme";
import { kindOf } from "../kinds";
import { TicketDetailScreen } from "./TicketDetailScreen";

interface MyTicketsScreenProps {
  active: boolean;
  language: AppLanguage;
  categories: CategoryItem[];
  /** Changes when the chat has news, so the list beside it is never behind. */
  news?: number;
  /** What the person has not answered yet. */
  questions: OpenQuestion[];
  /** The number of the complaint that is open. */
  selected: string | null;
  onSelect: (id: string | null) => void;
  /** Absent when the chat stands beside the list. */
  onNew?: () => void;
}

/** What waits for the person's own answer comes first, what is over comes last. */
const TURN: Partial<Record<Stage, number>> = { fixed: 0, closed: 2 };

function StageTag({ stage, label }: { stage: Stage; label: string }) {
  const attention = stage === "fixed" || stage === "reopened";
  const working = stage === "working";
  return (
    <Text
      style={[
        styles.tag,
        attention && state.waiting,
        working && state.working,
        stage === "closed" && state.done,
      ]}
    >
      {label}
    </Text>
  );
}

export function MyTicketsScreen({ active, language, categories, news, questions, selected, onSelect, onNew }: MyTicketsScreenProps) {
  const { baseUrl, getSessionId, isSessionCurrent, getActiveToken } = useCitizenAuth();
  const t = TRANSLATIONS[language];
  const [tickets, setTickets] = useState<CitizenGrievance[] | null>(null);
  const [pulling, setPulling] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(async () => {
    const session = getSessionId();
    const token = getActiveToken();
    if (!token) return;
    try {
      const items = await citizenApi.getMyGrievances(baseUrl, token);
      if (!isSessionCurrent(session)) return;
      setTickets(items);
      setError(null);
    } catch (err) {
      if (isSessionCurrent(session)) setError(err);
    }
  }, [baseUrl, getSessionId, isSessionCurrent, getActiveToken]);

  useEffect(() => {
    if (!active) return;
    void load();
    const timer = setInterval(() => void load(), 15000);
    return () => clearInterval(timer);
  }, [active, load, news]);

  useEffect(() => {
    if (!active || !selected) return;
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      onSelect(null);
      return true;
    });
    return () => sub.remove();
  }, [active, selected, onSelect]);

  /** The two lists load at different moments. A question about a complaint that has moved on is not shown. */
  const questionOf = (item: CitizenGrievance) => {
    const found = questions.find((q) => q.grievance_id === item.grievance_id);
    const stage = stageOf(item.status);
    if (!found || stage === "closed" || (found.question === "fixed") !== (stage === "fixed")) return undefined;
    return stage === "fixed" && !found.reminders.length ? undefined : found; // The tag says it already, until the first reminder.
  };
  const turn = (item: CitizenGrievance) => (questionOf(item) ? 0 : (TURN[stageOf(item.status)] ?? 1));

  const open = tickets?.find((item) => item.grievance_id === selected);
  if (open) {
    return (
      <TicketDetailScreen
        key={open.grievance_id}
        ticket={open}
        language={language}
        categories={categories}
        question={questionOf(open)}
        onBack={() => onSelect(null)}
        onChanged={(updated) =>
          setTickets((all) => all?.map((i) => (i.grievance_id === updated.grievance_id ? updated : i)) ?? all)
        }
      />
    );
  }

  return (
    <ScrollView
      refreshControl={
        <RefreshControl
          refreshing={pulling}
          tintColor={color.ink}
          onRefresh={() => {
            setPulling(true);
            void load().finally(() => setPulling(false));
          }}
        />
      }
    >
      <View style={[ui.page, styles.top]}>
        <Text accessibilityRole="header" style={ui.h1}>
          {t.listTitle}
        </Text>

      {error ? (
        <View style={{ gap: 8 }}>
          <Notice tone="attention">{errorText(error, language)}</Notice>
          <Button label={t.retry} onPress={() => void load()} />
        </View>
      ) : null}

      {!tickets && !error ? (
        <View accessibilityLabel={t.updating} style={styles.list}>
          {[0, 1, 2].map((n) => (
            <View key={n} style={[styles.row, styles.empty]}>
              <Skeleton height={20} width="60%" />
              <Skeleton height={16} width="80%" />
              <Skeleton height={24} width="35%" />
            </View>
          ))}
        </View>
      ) : null}

      {tickets?.length === 0 ? (
        <View style={[ui.card, { gap: 16 }]}>
          <View>
            <Text style={ui.h2}>{t.emptyTitle}</Text>
            <Text style={ui.body}>{t.emptyText}</Text>
          </View>
          {onNew ? <Button kind="primary" label={t.newComplaint} onPress={onNew} /> : null}
        </View>
      ) : null}

      {tickets && tickets.length > 0 ? (
        <View style={styles.list}>
          {[...tickets].sort((a, b) => turn(a) - turn(b)).map((item) => {
            const stage = stageOf(item.status);
            const question = questionOf(item);
            const name = categoryName(
              item.category_id,
              language,
              categories.find((c) => c.category_id === item.category_id)?.subcategory
            );
            const label = stageText(stage, t, item.resolution_actor === "AI_SYSTEM").label;
            return (
              <Pressable
                key={item.grievance_id}
                accessibilityRole="button"
                onPress={() => onSelect(item.grievance_id)}
                style={({ pressed }) => [
                  styles.row,
                  pressed && { backgroundColor: color.tint },
                ]}
              >
                <View style={styles.beside}>
                  <Stone stage={stage} due={item.due_at} t={t} />
                  <View style={styles.words}>
                    <View style={styles.state}>
                      <KindIcon icon={kindOf(item.category_id)} />
                      <Text style={[ui.h2, styles.name]}>{name}</Text>
                    </View>
                    <Text style={ui.small}>
                      {item.broad_location_locality}, {talukaName(item.broad_location_taluka, language)}
                    </Text>
                    <Text style={ui.small}>{formatDate(item.created_at, language)}</Text>
                  </View>
                  <Icon name="next" size={20} tint={color.muted} />
                </View>
                <View style={styles.foot}>
                  <StageTag stage={stage} label={label} />
                  <Way stage={stage} t={t} />
                  {question ? <ReminderNote question={question} language={language} /> : null}
                </View>
              </Pressable>
            );
          })}
        </View>
      ) : null}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  top: { paddingTop: 20, gap: 14 },
  list: { gap: 12 },
  row: { borderRadius: 6, backgroundColor: color.surface },
  empty: { padding: 20, gap: 14 },
  beside: { flexDirection: "row", alignItems: "center", gap: 14, padding: 16, paddingBottom: 12 },
  foot: { padding: 16, paddingTop: 0, gap: 12 },
  state: { flexDirection: "row", alignItems: "center", gap: 10 },
  name: { flex: 1 },
  words: { flex: 1, gap: 2 },
  tag: {
    alignSelf: "flex-start",
    paddingHorizontal: 10,
    paddingVertical: 2,
    borderRadius: 4,
    overflow: "hidden",
    fontFamily: bodyFont,
    fontSize: 14,
    lineHeight: 22,
    fontWeight: "600",
    backgroundColor: color.tint,
    color: color.ink,
  },
});
