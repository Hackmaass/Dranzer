import React, { useEffect, useRef, useState } from "react";
import { BackHandler, Linking, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from "react-native";
import { ApiError, citizenApi, type CategoryItem, type CitizenGrievance, type IntakeDraftResponse } from "../api/client";
import { PhotoPicker, PlacePicker, type Photo, type Place } from "../components/EvidencePicker";
import { TtsPlayButton } from "../components/TtsPlayButton";
import { Button, Notice, Skeleton } from "../components/ui";
import { VoiceRecorder, type VoiceClip } from "../components/VoiceRecorder";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import {
  categoryName,
  departmentName,
  errorText,
  fill,
  formatDate,
  talukaName,
  TRANSLATIONS,
  type AppLanguage,
} from "../i18n/translations";
import { color, ui } from "../theme";

interface ChatIntakeScreenProps {
  active: boolean;
  language: AppLanguage;
  categories: CategoryItem[];
  onSubmitted: (ticket: CitizenGrievance) => void;
  onOpenTicket: (ticket: CitizenGrievance) => void;
}

type Step = "tell" | "where" | "ask" | "check" | "sent";

const NO_PLACE: Place = { taluka: "", locality: "", lat: null, lng: null };
/** The server uses this text and category when it could not understand the complaint. */
const NOT_HEARD = "[Voice recording needs manual text verification]";
const UNSURE_CATEGORY = "C028";
const newKey = () => `app-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;

export function ChatIntakeScreen({ active, language, categories, onSubmitted, onOpenTicket }: ChatIntakeScreenProps) {
  const { baseUrl, authMode, citizenName, citizenPhone, getSessionId, isSessionCurrent, getActiveToken } =
    useCitizenAuth();
  const t = TRANSLATIONS[language];
  const noNumber = authMode === "anonymous";

  const [step, setStep] = useState<Step>("tell");
  const [text, setText] = useState("");
  const [clip, setClip] = useState<VoiceClip | null>(null);
  const [hide, setHide] = useState(false);
  const [place, setPlace] = useState<Place>(NO_PLACE);
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [draft, setDraft] = useState<IntakeDraftResponse | null>(null);
  const [words, setWords] = useState("");
  const [reply, setReply] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [notHeard, setNotHeard] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const [busy, setBusy] = useState(false);
  /** A text name or a failed request, so it changes language with the page. */
  const [error, setError] = useState<"needPlace" | "tooShort" | "needWords" | ApiError | Error | null>(null);
  const [sent, setSent] = useState<{ ticket: CitizenGrievance; changed: boolean } | null>(null);

  const uploaded = useRef<{ uri: string; hidden: boolean; id: string } | null>(null);
  /** One question at most: true once the server has asked it for this complaint. */
  const asked = useRef(false);
  /** The words as the citizen last corrected them, when the complaint was spoken. */
  const corrected = useRef<string | null>(null);
  const sendKey = useRef(newKey());
  const scroll = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const anonymous = noNumber || hide;

  /** Going back keeps what was corrected or answered on the last page. */
  const backToPlace = () => {
    const kept = words.trim();
    if (step === "check" && kept.length >= 5) {
      if (clip) corrected.current = kept;
      else setText(kept);
    }
    goTo("where");
  };

  const goTo = (next: Step) => {
    setError(null);
    setStep(next);
    scroll.current?.scrollTo({ y: 0, animated: false });
  };

  useEffect(() => {
    if (!active) return;
    const sub = BackHandler.addEventListener("hardwareBackPress", () => {
      if (busy) return true;
      if (step === "where") goTo("tell");
      else if (step === "ask" || step === "check") backToPlace();
      else return false;
      return true;
    });
    return () => sub.remove();
  }, [active, step, busy, words, clip]);

  /** With an answer, the server reads the complaint and the answer together and does not ask again. */
  const prepare = async (answer?: string) => {
    const session = getSessionId();
    const token = getActiveToken();
    if (!token) return;
    if (!place.taluka || place.locality.trim().length < 2) {
      setError("needPlace");
      return;
    }
    const spoken = answer === undefined && corrected.current === null ? clip : null;
    setBusy(true);
    setError(null);
    try {
      if (photo && (uploaded.current?.uri !== photo.uri || uploaded.current.hidden !== anonymous)) {
        const res = await citizenApi.uploadImage(baseUrl, token, photo.uri, photo.mimeType, anonymous);
        if (!isSessionCurrent(session)) return;
        uploaded.current = { uri: photo.uri, hidden: anonymous, id: res.attachment_id };
      }
      const res = await citizenApi.createIntakeDraft(baseUrl, token, {
        complaint_text:
          answer !== undefined && draft && draft.transcript_text !== NOT_HEARD
            ? draft.transcript_text
            : (corrected.current ?? text.trim()),
        follow_up_answer: answer ?? (asked.current ? "" : undefined),
        language,
        taluka: place.taluka,
        locality: place.locality.trim(),
        geo_lat: place.lat,
        geo_lng: place.lng,
        attachment_id: photo ? uploaded.current?.id : null,
        audio_base64: spoken?.base64,
        audio_mime_type: spoken?.mimeType,
        audio_seconds: spoken?.seconds,
        anonymous,
      });
      if (!isSessionCurrent(session)) return;
      setDraft(res);
      setNotHeard(res.transcript_text === NOT_HEARD);
      setWords(res.transcript_text === NOT_HEARD ? text : res.transcript_text || text);
      setCategoryId(res.suggested_category_id);
      setChoosing(false);
      sendKey.current = newKey();
      setReply("");
      if (res.follow_up_question) asked.current = true;
      goTo(res.follow_up_question ? "ask" : "check");
    } catch (err) {
      if (isSessionCurrent(session)) setError(err as Error);
    } finally {
      if (isSessionCurrent(session)) setBusy(false);
    }
  };

  const send = async () => {
    const session = getSessionId();
    const token = getActiveToken();
    if (!token || !draft) return;
    const finalWords = words.trim();
    if (finalWords.length < 5) {
      setError("tooShort");
      return;
    }
    const chosen = categories.find((c) => c.category_id === categoryId);
    setBusy(true);
    setError(null);
    try {
      const ticket = await citizenApi.submitConfirmedGrievance(
        baseUrl,
        token,
        {
          raw_complaint_text: finalWords,
          english_complaint_text:
            finalWords === (draft.transcript_text || "").trim() ? draft.english_complaint_text : finalWords,
          original_language: draft.detected_language || language,
          category_id: categoryId,
          broad_location_taluka: draft.broad_location_taluka,
          broad_location_locality: draft.broad_location_locality,
          geo_lat: draft.geo_lat,
          geo_lng: draft.geo_lng,
          attachment_id: photo ? (uploaded.current?.id ?? null) : null,
          ai_image_assessment: draft.ai_image_assessment,
          audio_base64: clip?.base64,
          audio_mime_type: clip?.mimeType,
          sentiment: draft.sentiment,
          confidence_score: draft.confidence_score,
          draft_token: draft.draft_token,
          anonymous: Boolean(anonymous || draft.identity_hiding_preview || chosen?.identity_hiding),
          citizen_name: anonymous ? undefined : citizenName || undefined,
          citizen_phone: anonymous ? undefined : citizenPhone || undefined,
          confirmed_by_citizen: true,
        },
        sendKey.current
      );
      if (!isSessionCurrent(session)) return;
      setSent({ ticket, changed: ticket.category_id !== categoryId });
      setDraft(null);
      setText("");
      setClip(null);
      setPhoto(null);
      setPlace(NO_PLACE);
      uploaded.current = null;
      asked.current = false;
      corrected.current = null;
      sendKey.current = newKey();
      goTo("sent");
      onSubmitted(ticket);
    } catch (err) {
      if (isSessionCurrent(session)) setError(err as Error);
    } finally {
      if (isSessionCurrent(session)) setBusy(false);
    }
  };

  const errorMessage = typeof error === "string" ? t[error] : error ? errorText(error, language) : null;
  /** The server sometimes adds notes meant for officers to this list. */
  const missing = draft?.missing_details.filter((item) => !/confidence|category/i.test(item)) ?? [];

  const typeName = (id: string) =>
    categoryName(id, language, categories.find((c) => c.category_id === id)?.subcategory);
  const deptName = (id: string) =>
    departmentName(
      id,
      language,
      categories.find((c) => c.responsible_department_id === id)?.responsible_department
    );

  const draftType = categoryId === UNSURE_CATEGORY ? t.unsureType : typeName(categoryId);

  const number = step === "tell" ? 1 : step === "where" || step === "ask" ? 2 : 3;
  const chosen = categories.find((c) => c.category_id === categoryId);
  const danger = Boolean(chosen?.sensitive || draft?.urgency === "CRITICAL");
  const personReviews = Boolean(danger || draft?.requires_human_review_preview);

  return (
    <ScrollView
      ref={scroll}
      contentContainerStyle={ui.page}
      keyboardShouldPersistTaps="handled"
      automaticallyAdjustKeyboardInsets
    >
      {step !== "sent" ? (
        <View style={styles.progress}>
          <Text style={ui.small}>{fill(t.step, { n: number })}</Text>
          <View style={styles.bars}>
            {[1, 2, 3].map((n) => (
              <View key={n} style={[styles.barPart, n <= number && styles.barDone]} />
            ))}
          </View>
        </View>
      ) : null}

      {step === "tell" ? (
        <>
          <View>
            <Text accessibilityRole="header" style={ui.h1}>
              {t.tellTitle}
            </Text>
            <Text style={[ui.body, { color: color.muted }]}>{t.tellHint}</Text>
          </View>
          <VoiceRecorder
            clip={clip}
            onChange={(next) => {
              corrected.current = null;
              setClip(next);
            }}
            t={t}
          />
          <View>
            <Text style={ui.label}>{t.orType}</Text>
            <TextInput
              accessibilityLabel={t.orType}
              multiline
              value={text}
              onChangeText={(value) => {
                corrected.current = null;
                setText(value);
              }}
              placeholder={t.tellPlaceholder}
              placeholderTextColor={color.muted}
              maxLength={4000}
              style={[ui.input, styles.textarea]}
            />
          </View>
          {noNumber ? (
            <Text style={ui.small}>{t.hiddenAlready}</Text>
          ) : (
            <View style={styles.switchRow}>
              <View style={styles.grow}>
                <Text style={ui.strong}>{t.hideMe}</Text>
                <Text style={ui.small}>{t.hideMeNote}</Text>
              </View>
              <Switch
                accessibilityLabel={t.hideMe}
                value={hide}
                onValueChange={setHide}
                trackColor={{ false: color.control, true: color.brand }}
                thumbColor="#FFFFFF"
              />
            </View>
          )}
          {errorMessage ? <Notice tone="attention">{errorMessage}</Notice> : null}
          <Button
            kind="primary"
            label={t.next}
            onPress={() => {
              if (!clip && text.trim().length < 5) setError("needWords");
              else goTo("where");
            }}
          />
        </>
      ) : null}

      {step === "where" ? (
        busy ? (
          <View accessibilityLiveRegion="polite" style={{ gap: 16 }}>
            <Text style={ui.h2}>{t.preparing}</Text>
            <Skeleton height={96} />
            <Skeleton height={56} />
            <Skeleton height={56} />
          </View>
        ) : (
          <>
            <Text accessibilityRole="header" style={ui.h1}>
              {t.whereTitle}
            </Text>
            <PlacePicker place={place} onChange={setPlace} language={language} t={t} />
            <PhotoPicker photo={photo} onChange={setPhoto} t={t} />
            {errorMessage ? <Notice tone="attention">{errorMessage}</Notice> : null}
            <View style={styles.actions}>
              <Button label={t.back} onPress={() => goTo("tell")} />
              <Button kind="primary" style={styles.grow} label={t.prepare} onPress={() => void prepare()} />
            </View>
          </>
        )
      ) : null}

      {step === "ask" && draft?.follow_up_question ? (
        <>
          <Text accessibilityRole="header" accessibilityLiveRegion="polite" style={ui.h1}>
            {t.oneQuestion}
          </Text>
          <Text style={ui.body}>{draft.follow_up_question}</Text>
          <TtsPlayButton language={language} text={draft.follow_up_question} />
          <TextInput
            accessibilityLabel={draft.follow_up_question}
            multiline
            editable={!busy}
            value={reply}
            onChangeText={setReply}
            maxLength={1000}
            style={[ui.input, styles.textarea]}
          />
          {errorMessage ? <Notice tone="attention">{errorMessage}</Notice> : null}
          <View style={styles.actions}>
            <Button label={t.skip} disabled={busy} onPress={() => goTo("check")} />
            <Button
              kind="primary"
              style={styles.grow}
              label={busy ? t.preparing : t.next}
              busy={busy}
              onPress={() => (reply.trim() ? void prepare(reply.trim()) : goTo("check"))}
            />
          </View>
        </>
      ) : null}

      {step === "check" && draft ? (
        <>
          <View>
            <Text accessibilityRole="header" style={ui.h1}>
              {t.checkTitle}
            </Text>
            <Text style={[ui.body, { color: color.muted }]}>{t.checkHint}</Text>
          </View>
          {danger ? (
            <View style={styles.danger}>
              <Notice tone="danger">{t.danger}</Notice>
              <Button label={t.call112} onPress={() => void Linking.openURL("tel:112")} />
            </View>
          ) : null}
          <View>
            <Text style={ui.label}>{t.yourWords}</Text>
            {notHeard && words.trim().length < 5 ? (
              <Text style={[ui.body, { color: color.amber, marginBottom: 8 }]}>{t.notHeard}</Text>
            ) : null}
            <TextInput
              accessibilityLabel={t.yourWords}
              multiline
              editable={!busy}
              value={words}
              onChangeText={setWords}
              maxLength={4000}
              style={[ui.input, styles.textarea]}
            />
          </View>
          <View style={ui.card}>
            <View style={styles.fact}>
              <View style={styles.grow}>
                <Text style={ui.small}>{t.problemType}</Text>
                <Text style={ui.strong}>{draftType}</Text>
              </View>
              <Button
                kind="quiet"
                label={choosing ? t.cancel : t.change}
                accessibilityLabel={`${t.problemType}: ${choosing ? t.cancel : t.change}`}
                disabled={busy || categories.length === 0}
                onPress={() => setChoosing((v) => !v)}
              />
            </View>
            {choosing ? (
              <ScrollView nestedScrollEnabled style={styles.types} accessibilityRole="radiogroup">
                {categories.map((c) => (
                  <Pressable
                    key={c.category_id}
                    accessibilityRole="radio"
                    accessibilityState={{ checked: c.category_id === categoryId }}
                    aria-checked={c.category_id === categoryId}
                    onPress={() => {
                      setCategoryId(c.category_id);
                      setChoosing(false);
                    }}
                    style={[styles.type, c.category_id === categoryId && { backgroundColor: color.brandTint }]}
                  >
                    <Text style={c.category_id === categoryId ? ui.strong : ui.body}>{typeName(c.category_id)}</Text>
                  </Pressable>
                ))}
              </ScrollView>
            ) : null}
            {chosen ? (
              <View style={styles.factLine}>
                <Text style={ui.small}>{t.goesTo}</Text>
                <Text style={ui.body}>{deptName(chosen.responsible_department_id)}</Text>
              </View>
            ) : null}
            <View style={styles.factLine}>
              <Text style={ui.small}>{t.place}</Text>
              <Text style={ui.body}>
                {draft.broad_location_locality}, {talukaName(draft.broad_location_taluka, language)}
              </Text>
              {photo ? <Text style={ui.small}>{t.photoAdded}</Text> : null}
            </View>
          </View>
          {language === "en" && !notHeard && missing.length > 0 ? (
            <Notice tone="info">{`${t.addMore} ${missing.join(", ")}`}</Notice>
          ) : null}
          {draft.answer_preview && words.trim() === draft.transcript_text.trim() ? (
            <View style={ui.card}>
              <Text style={ui.strong}>{t.answerTitle}</Text>
              <Text style={ui.body}>{draft.answer_preview}</Text>
            </View>
          ) : personReviews ? (
            <Text style={ui.body}>{t.personReviews}</Text>
          ) : null}
          <TtsPlayButton
            language={language}
            text={`${words}. ${t.problemType}: ${draftType}. ${t.place}: ${draft.broad_location_locality}, ${talukaName(draft.broad_location_taluka, language)}.`}
          />
          {errorMessage ? <Notice tone="attention">{errorMessage}</Notice> : null}
          <View style={styles.actions}>
            <Button label={t.back} disabled={busy} onPress={backToPlace} />
            <Button
              kind="primary"
              style={styles.grow}
              label={busy ? t.sending : t.send}
              busy={busy}
              onPress={() => void send()}
            />
          </View>
        </>
      ) : null}

      {step === "sent" && sent ? (
        <>
          <View accessibilityLiveRegion="polite" style={{ gap: 8 }}>
            <Text accessibilityRole="header" style={ui.h1}>
              {t.sentTitle}
            </Text>
            <Text style={ui.body}>
              {sent.ticket.resolution_actor === "AI_SYSTEM" ? sent.ticket.resolution_text : fill(t.sentNext, {
                dept: deptName(sent.ticket.department_id),
                date: formatDate(sent.ticket.due_at, language),
              })}{" "}
              {["In Progress", "Auto-Resolved"].includes(sent.ticket.status) ? "" : t.sentReview}
            </Text>
          </View>
          <View style={ui.card}>
            <Text style={ui.small}>{t.sentNumber}</Text>
            <Text selectable style={ui.h2}>
              {sent.ticket.grievance_id}
            </Text>
          </View>
          {sent.changed ? (
            <Notice tone="info">{fill(t.typeChanged, { type: typeName(sent.ticket.category_id) })}</Notice>
          ) : null}
          <Button kind="primary" label={t.viewComplaint} onPress={() => onOpenTicket(sent.ticket)} />
          <Button
            label={t.another}
            onPress={() => {
              setSent(null);
              goTo("tell");
            }}
          />
        </>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  progress: { gap: 8 },
  bars: { flexDirection: "row", gap: 8 },
  barPart: { flex: 1, height: 4, borderRadius: 2, backgroundColor: color.line },
  barDone: { backgroundColor: color.brand },
  textarea: { minHeight: 128, lineHeight: 26, textAlignVertical: "top" },
  switchRow: { flexDirection: "row", alignItems: "center", gap: 16, minHeight: 48 },
  grow: { flex: 1 },
  actions: { flexDirection: "row", gap: 8 },
  danger: { gap: 8 },
  fact: { flexDirection: "row", alignItems: "center", gap: 8 },
  factLine: { marginTop: 12, paddingTop: 12, borderTopWidth: 1, borderTopColor: color.line },
  types: { maxHeight: 300, marginTop: 8, borderWidth: 1, borderColor: color.line, borderRadius: 8 },
  type: { minHeight: 48, paddingHorizontal: 16, paddingVertical: 10, justifyContent: "center" },
});
