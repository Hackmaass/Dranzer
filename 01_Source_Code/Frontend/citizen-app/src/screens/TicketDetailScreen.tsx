import React, { useState } from "react";
import { Linking, Pressable, ScrollView, StyleSheet, Text, TextInput, useWindowDimensions, View } from "react-native";
import { citizenApi, type AppealReason, type CategoryItem, type CitizenGrievance, type OpenQuestion } from "../api/client";
import { AuthenticatedTicketImage } from "../components/AuthenticatedTicketImage";
import { useBack } from "../components/Back";
import { ListenButton } from "../components/ListenButton";
import { Steps, Stone, stoneWords } from "../components/Milestone";
import { Band } from "../components/Plate";
import { Button, Fact, Notice, ReminderNote } from "../components/ui";
import { useReader } from "../chat/useTalk";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import {
  categoryName,
  departmentName,
  errorText,
  fill,
  formatDate,
  formatHour,
  stageOf,
  stageText,
  talukaName,
  TRANSLATIONS,
  type AppLanguage,
} from "../i18n/translations";
import { color, pane, round, tall, ui, WIDE } from "../theme";

interface TicketDetailScreenProps {
  ticket: CitizenGrievance;
  language: AppLanguage;
  categories: CategoryItem[];
  question?: OpenQuestion;
  onBack: () => void;
  onChanged: (updated: CitizenGrievance) => void;
}

export function TicketDetailScreen({ ticket, language, categories, question, onBack, onChanged }: TicketDetailScreenProps) {
  const { baseUrl, getSessionId, isSessionCurrent, getActiveToken } = useCitizenAuth();
  const t = TRANSLATIONS[language];
  const reader = useReader(language);
  const [reopening, setReopening] = useState(false);
  const [reason, setReason] = useState("");
  const [code, setCode] = useState<AppealReason | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<"needReason" | "needChoice" | Error | null>(null);
  const [done, setDone] = useState<"thanks" | "reopened" | null>(null);

  useBack(reopening, () => setReopening(false));

  const stage = stageOf(ticket.status);
  const answered = ticket.resolution_actor === "AI_SYSTEM";
  const status = stageText(stage, t, answered);
  const category = categories.find((c) => c.category_id === ticket.category_id);
  const name = categoryName(ticket.category_id, language, category?.subcategory);
  const department = departmentName(
    ticket.department_id,
    language,
    categories.find((c) => c.responsible_department_id === ticket.department_id)?.responsible_department
  );
  const open = stage !== "closed" && stage !== "fixed";
  const late = open && new Date(ticket.due_at).getTime() < Date.now();

  const wide = useWindowDimensions().width >= WIDE;
  const turn = stage === "fixed";
  const onBand = { color: turn ? color.ink : color.onPaint };

  const spoken = stoneWords(ticket.due_at, t);

  const answer = async (action: "confirm" | "dispute") => {
    const session = getSessionId();
    const token = getActiveToken();
    if (!token) return;
    // An answer to a question gets words. A repair gets a reason to choose, and words only if the person likes.
    if (action === "dispute" && (answered ? reason.trim().length < 3 : !code)) {
      setError(answered ? "needReason" : "needChoice");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await citizenApi.disputeOrConfirm(baseUrl, token, ticket.grievance_id, {
        action,
        reason: action === "dispute" ? reason.trim() || undefined : undefined,
        reason_code: action === "dispute" && !answered ? code ?? undefined : undefined,
      });
      if (!isSessionCurrent(session)) return;
      setReason("");
      setCode(null);
      setReopening(false);
      setDone(action === "confirm" ? "thanks" : "reopened");
      onChanged(updated);
    } catch (err) {
      if (isSessionCurrent(session)) setError(err as Error);
    } finally {
      if (isSessionCurrent(session)) setBusy(false);
    }
  };

  return (
    <ScrollView keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets contentContainerStyle={[styles.page, wide && styles.pageWide]}>
      <Band turn={turn} width={wide ? 1160 : 640}>
        {/* On a phone the arrow at the top of the screen goes back. */}
        {wide ? <Button kind="quiet" onDark={!turn} label={t.back} onPress={onBack} style={styles.back} /> : null}
        <View style={styles.title}>
          <View style={styles.rim}>
            <Stone stage={stage} due={ticket.due_at} t={t} />
          </View>
          <View style={styles.fill}>
            <Text accessibilityRole="header" style={[ui.h1, tall(wide ? 60 : 40), onBand]}>
              {name}
            </Text>
            <Text style={[ui.body, onBand]}>
              {ticket.broad_location_locality}, {talukaName(ticket.broad_location_taluka, language)}
            </Text>
            <Text style={[ui.small, onBand]}>{ticket.grievance_id}</Text>
          </View>
        </View>
      </Band>
      <View style={[ui.page, styles.top, wide && styles.halves]}>

      <View style={[styles.card, styles.way, wide && styles.fill]}>
      <Steps stage={stage} t={t} now={status.label}>
        <Text style={ui.body}>{status.sentence}</Text>
        {(done === "thanks" && stage === "closed") || (done === "reopened" && stage === "reopened") ? <Notice tone="info">{t[done]}</Notice> : null}
        {late ? <Notice tone="attention">{t.late}</Notice> : null}
        {ticket.appeal ? (
          <Notice tone="info">{fill(t.appealWith, { who: t.appealLevels[ticket.appeal.role], when: formatHour(ticket.appeal.due_at, language) })}</Notice>
        ) : null}

        {question ? <ReminderNote question={question} language={language} /> : null}
        {stage === "fixed" && !reopening ? (
          <View style={{ gap: 8 }}>
            <Button kind="primary" label={answered ? t.yesAnswered : t.yesFixed} busy={busy} onPress={() => void answer("confirm")} />
            <Button label={answered ? t.notAnswered : t.notFixed} disabled={busy} onPress={() => setReopening(true)} />
          </View>
        ) : null}
        {stage === "closed" && !reopening ? (
          <Button kind="quiet" label={answered ? t.notAnswered : t.notFixed} onPress={() => setReopening(true)} />
        ) : null}
        {reopening ? (
          <View style={{ gap: 8 }}>
            <Text style={ui.strong}>{t.whyNot}</Text>
            {answered ? null : (
              <>
                <View accessibilityRole="radiogroup" accessibilityLabel={t.whyNot} style={{ gap: 8 }}>
                  {(Object.keys(t.appealReasons) as AppealReason[]).map((name) => (
                    <Pressable
                      key={name}
                      accessibilityRole="radio"
                      aria-checked={code === name}
                      onPress={() => {
                        setCode(name);
                        setError(null);
                      }}
                      style={[styles.reason, code === name && styles.reasonOn]}
                    >
                      <View style={[styles.mark, code === name && styles.markOn]} />
                      <Text style={[ui.body, styles.fill, code === name && ui.strong]}>{t.appealReasons[name]}</Text>
                    </Pressable>
                  ))}
                </View>
                <Text style={ui.label}>{t.appealNote}</Text>
              </>
            )}
            <TextInput
              accessibilityLabel={answered ? t.whyNot : t.appealNote}
              autoFocus={answered}
              multiline
              value={reason}
              onChangeText={(value) => {
                setReason(value);
                setError(null);
              }}
              maxLength={1000}
              style={[ui.input, styles.textarea]}
            />
            <Button kind="primary" label={answered ? t.reopen : t.appeal} busy={busy} onPress={() => void answer("dispute")} />
            <Button label={t.cancel} disabled={busy} onPress={() => setReopening(false)} />
          </View>
        ) : null}
        {error ? <Notice tone="attention">{typeof error === "string" ? t[error] : errorText(error, language)}</Notice> : null}
        <ListenButton
          t={t}
          on={reader.reading !== null}
          onPress={() =>
            void reader.read(
              ticket.grievance_id,
              `${name}. ${status.label}. ${status.sentence} ${open ? `${t.targetDate}: ${formatDate(ticket.due_at, language)}. ${spoken.big} ${spoken.small}.` : ""}`
            )
          }
        />
        {reader.silent ? <Text style={ui.small}>{t.noVoice}</Text> : null}
      </Steps>
      </View>
      <View style={[styles.rest, wide && styles.fill]}>
      <View style={[styles.card, styles.facts]}>
        <View style={styles.first}>
        <Fact label={t.targetDate} value={open ? formatDate(ticket.due_at, language) : ""} />
        <Fact label={t.department} value={department} />
        <Fact label={t.sentOn} value={formatDate(ticket.created_at, language)} />
      </View>
      </View>

      {ticket.resolution_text && (stage === "fixed" || stage === "closed") ? (
        <View style={styles.card}>
          <Text style={ui.h2}>{answered ? t.answerTitle : t.whatWasDone}</Text>
          <Text style={ui.body}>{ticket.resolution_text}</Text>
        </View>
      ) : null}
      {ticket.after_image_url ? (
        <AuthenticatedTicketImage
          grievanceId={ticket.grievance_id}
          kind="after"
          mediaVersion={ticket.after_media_version}
          label={t.photoAfter}
          t={t}
        />
      ) : null}

      {ticket.identity_hiding ? <Text style={ui.small}>{t.privacy}</Text> : null}

      {ticket.image_url ? (
        <AuthenticatedTicketImage
          grievanceId={ticket.grievance_id}
          kind="before"
          mediaVersion={ticket.before_media_version}
          label={t.photoBefore}
          t={t}
        />
      ) : null}

      {ticket.langfuse_trace_url ? (
        <Button
          kind="quiet"
          style={styles.back}
          label={t.howDecided}
          onPress={() => void Linking.openURL(ticket.langfuse_trace_url!)}
        />
      ) : null}
      </View>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  page: { paddingHorizontal: 12, paddingTop: 4 },
  pageWide: { paddingHorizontal: 24, paddingTop: 24 },
  halves: { maxWidth: 1160, flexDirection: "row", alignItems: "flex-start", gap: 16 },
  rest: { gap: 12 },
  top: { paddingHorizontal: 0, paddingTop: 12, gap: 12 },
  card: { ...pane, padding: 18, gap: 8 },
  /** The last step brings its own room below. */
  way: { paddingBottom: 0 },
  facts: { gap: 0, paddingVertical: 10, overflow: "hidden" },
  /** The first fact needs no line above it: the edge of the card is there. */
  first: { marginTop: -11, paddingTop: 0 },
  /** Without it a black cap is lost on the green plate. */
  rim: { paddingTop: 2, borderTopLeftRadius: 41, borderTopRightRadius: 41, backgroundColor: color.surface },
  back: { alignSelf: "flex-start", marginLeft: -8 },
  title: { flexDirection: "row", alignItems: "center", gap: 16 },
  fill: { flex: 1 },
  reason: { minHeight: 52, flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 16, paddingVertical: 10, borderWidth: 1, borderColor: color.control, borderRadius: round.part },
  reasonOn: { borderColor: color.ink, backgroundColor: color.tint },
  mark: { width: 20, height: 20, borderRadius: 10, borderWidth: 2, borderColor: color.control, backgroundColor: color.surface },
  markOn: { borderWidth: 6, borderColor: color.paint },
  textarea: { minHeight: 96, borderRadius: round.part, lineHeight: 26, textAlignVertical: "top" },
});
