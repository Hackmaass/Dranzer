import React, { useState } from "react";
import { Linking, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { citizenApi, type CategoryItem, type CitizenGrievance } from "../api/client";
import { AuthenticatedTicketImage } from "../components/AuthenticatedTicketImage";
import { ListenButton } from "../components/ListenButton";
import { Stone, stoneWords, Way } from "../components/Milestone";
import { Button, Notice } from "../components/ui";
import { useReader } from "../chat/useTalk";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import {
  categoryName,
  departmentName,
  errorText,
  formatDate,
  stageOf,
  stageText,
  talukaName,
  TRANSLATIONS,
  type AppLanguage,
} from "../i18n/translations";
import { ui } from "../theme";

interface TicketDetailScreenProps {
  ticket: CitizenGrievance;
  language: AppLanguage;
  categories: CategoryItem[];
  onBack: () => void;
  onChanged: (updated: CitizenGrievance) => void;
}

export function TicketDetailScreen({ ticket, language, categories, onBack, onChanged }: TicketDetailScreenProps) {
  const { baseUrl, getSessionId, isSessionCurrent, getActiveToken } = useCitizenAuth();
  const t = TRANSLATIONS[language];
  const reader = useReader(language);
  const [reopening, setReopening] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<"needReason" | Error | null>(null);
  const [done, setDone] = useState<"thanks" | "reopened" | null>(null);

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

  const spoken = stoneWords(ticket.due_at, t);

  const answer = async (action: "confirm" | "dispute") => {
    const session = getSessionId();
    const token = getActiveToken();
    if (!token) return;
    if (action === "dispute" && reason.trim().length < 3) {
      setError("needReason");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const updated = await citizenApi.disputeOrConfirm(baseUrl, token, ticket.grievance_id, {
        action,
        reason: action === "dispute" ? reason.trim() : undefined,
      });
      if (!isSessionCurrent(session)) return;
      setReason("");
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
    <ScrollView contentContainerStyle={ui.page} keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
      <View>
        <Button kind="quiet" label={t.back} onPress={onBack} style={styles.back} />
        <View style={styles.title}>
          <Stone stage={stage} due={ticket.due_at} t={t} />
          <View style={styles.fill}>
            <Text accessibilityRole="header" style={ui.h1}>
              {name}
            </Text>
            <Text style={ui.small}>
              {ticket.broad_location_locality}, {talukaName(ticket.broad_location_taluka, language)} · {ticket.grievance_id}
            </Text>
          </View>
        </View>
      </View>

      <View style={[ui.card, { gap: 16 }]}>
        <View>
          <Text style={ui.h2}>{status.label}</Text>
          <Text style={ui.body}>{status.sentence}</Text>
        </View>
        <Way stage={stage} t={t} named />
        <View style={styles.pair}>
          <Fact label={t.department} value={department} />
          {open ? <Fact label={t.targetDate} value={formatDate(ticket.due_at, language)} /> : null}
        </View>
        {(done === "thanks" && stage === "closed") || (done === "reopened" && stage === "reopened") ? <Notice tone="info">{t[done]}</Notice> : null}
        {late ? <Notice tone="attention">{t.late}</Notice> : null}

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
            <TextInput
              accessibilityLabel={t.whyNot}
              autoFocus
              multiline
              value={reason}
              onChangeText={(value) => {
                setReason(value);
                setError(null);
              }}
              maxLength={1000}
              style={[ui.input, styles.textarea]}
            />
            <View style={styles.row}>
              <Button label={t.cancel} disabled={busy} onPress={() => setReopening(false)} />
              <Button
                kind="primary"
                style={{ flex: 1 }}
                label={t.reopen}
                busy={busy}
                onPress={() => void answer("dispute")}
              />
            </View>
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
      </View>

      {ticket.resolution_text && (stage === "fixed" || stage === "closed") ? (
        <View style={{ gap: 8 }}>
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

      <View style={styles.facts}>
        <Fact label={t.sentOn} value={formatDate(ticket.created_at, language)} />
        {ticket.identity_hiding ? <Text style={ui.small}>{t.privacy}</Text> : null}
      </View>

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
    </ScrollView>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.fact}>
      <Text style={ui.small}>{label}</Text>
      <Text style={ui.strong}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  back: { alignSelf: "flex-start", marginLeft: -8 },
  title: { flexDirection: "row", alignItems: "center", gap: 16 },
  fill: { flex: 1 },
  textarea: { minHeight: 96, lineHeight: 26, textAlignVertical: "top" },
  row: { flexDirection: "row", gap: 8 },
  facts: { gap: 12 },
  pair: { flexDirection: "row", flexWrap: "wrap", gap: 16 },
  fact: { flexGrow: 1, flexBasis: 130 },
});
