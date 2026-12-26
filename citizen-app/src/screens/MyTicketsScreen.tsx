import React, { useCallback, useEffect, useState } from "react";
import { BackHandler, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from "react-native";
import { citizenApi, type CategoryItem, type CitizenGrievance } from "../api/client";
import { Button, Notice, Skeleton } from "../components/ui";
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
import { bodyFont, color, ui } from "../theme";
import { TicketDetailScreen } from "./TicketDetailScreen";

interface MyTicketsScreenProps {
  active: boolean;
  language: AppLanguage;
  categories: CategoryItem[];
  selected: CitizenGrievance | null;
  onSelect: (ticket: CitizenGrievance | null) => void;
  onNew: () => void;
}

export function StageTag({ stage, label }: { stage: Stage; label: string }) {
  const attention = stage === "fixed" || stage === "reopened";
  const working = stage === "working";
  return (
    <Text
      style={[
        styles.tag,
        attention && { backgroundColor: color.amberTint, color: color.amber },
        working && { backgroundColor: color.brandTint, color: color.brandDark },
      ]}
    >
      {label}
    </Text>
  );
}

export function MyTicketsScreen({ active, language, categories, selected, onSelect, onNew }: MyTicketsScreenProps) {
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
  }, [active, load]);

  useEffect(() => {
    if (!active || !selected) return;
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      onSelect(null);
      return true;
    });
    return () => sub.remove();
  }, [active, selected, onSelect]);

  if (selected) {
    const live = tickets?.find((item) => item.grievance_id === selected.grievance_id) || selected;
    return (
      <TicketDetailScreen
        key={selected.grievance_id}
        ticket={live}
        language={language}
        categories={categories}
        onBack={() => onSelect(null)}
        onChanged={(updated) => {
          setTickets((all) => all?.map((i) => (i.grievance_id === updated.grievance_id ? updated : i)) ?? all);
          onSelect(updated);
        }}
      />
    );
  }

  return (
    <ScrollView
      contentContainerStyle={ui.page}
      refreshControl={
        <RefreshControl
          refreshing={pulling}
          tintColor={color.brand}
          onRefresh={() => {
            setPulling(true);
            void load().finally(() => setPulling(false));
          }}
        />
      }
    >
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
            <View key={n} style={[styles.row, n > 0 && styles.rowLine]}>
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
          <Button kind="primary" label={t.newTab} onPress={onNew} />
        </View>
      ) : null}

      {tickets && tickets.length > 0 ? (
        <View style={styles.list}>
          {tickets.map((item, index) => {
            const stage = stageOf(item.status);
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
                accessibilityLabel={`${name}, ${label}`}
                onPress={() => onSelect(item)}
                style={({ pressed }) => [
                  styles.row,
                  index > 0 && styles.rowLine,
                  pressed && { backgroundColor: color.brandTint },
                ]}
              >
                <Text style={ui.strong}>{name}</Text>
                <Text style={ui.small}>
                  {item.broad_location_locality}, {talukaName(item.broad_location_taluka, language)} ·{" "}
                  {formatDate(item.created_at, language)}
                </Text>
                <StageTag stage={stage} label={label} />
              </Pressable>
            );
          })}
        </View>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  list: { borderWidth: 1, borderColor: color.line, borderRadius: 12, backgroundColor: color.surface, overflow: "hidden" },
  row: { padding: 16, gap: 6 },
  rowLine: { borderTopWidth: 1, borderTopColor: color.line },
  tag: {
    alignSelf: "flex-start",
    marginTop: 4,
    paddingHorizontal: 8,
    paddingVertical: 2,
    borderRadius: 4,
    overflow: "hidden",
    fontFamily: bodyFont,
    fontSize: 14,
    lineHeight: 22,
    fontWeight: "600",
    backgroundColor: "#EDF1EE",
    color: color.ink,
  },
});
