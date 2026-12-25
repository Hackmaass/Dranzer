import { citizenHeadingFont, citizenBodyFont } from "../theme";
import React, { useEffect, useState } from "react";
import {
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import {
  citizenApi,
  type CategoryItem,
  type CitizenGrievance,
  type IntakeDraftResponse,
} from "../api/client";
import { EvidencePicker } from "../components/EvidencePicker";
import { LanguageSelector } from "../components/LanguageSelector";
import { TtsPlayButton } from "../components/TtsPlayButton";
import { VoiceRecorder } from "../components/VoiceRecorder";
import { useCitizenAuth } from "../context/CitizenAuthContext";
import { TRANSLATIONS, type AppLanguage } from "../i18n/translations";

interface ChatIntakeScreenProps {
  language: AppLanguage;
  onChangeLanguage: (lang: AppLanguage) => void;
  onSubmitted: (ticket: CitizenGrievance) => void;
  renderTtsButton?: (text: string, lang: AppLanguage) => React.ReactNode;
}

export function ChatIntakeScreen({
  language,
  onChangeLanguage,
  onSubmitted,
  renderTtsButton,
}: ChatIntakeScreenProps) {
  const {
    baseUrl,
    token,
    authMode,
    citizenName,
    citizenPhone,
    getSessionId,
    isSessionCurrent,
    getActiveToken,
  } = useCitizenAuth();
  const t = TRANSLATIONS[language];
  const isAnonymousSession = authMode === "anonymous";

  const [text, setText] = useState("");
  const [taluka, setTaluka] = useState("Nanded");
  const [locality, setLocality] = useState("Vazirabad");
  const [geoLat, setGeoLat] = useState<number | null>(null);
  const [geoLng, setGeoLng] = useState<number | null>(null);
  const [photoUri, setPhotoUri] = useState<string | null>(null);
  const [photoMime, setPhotoMime] = useState<string | null>(null);
  const [audioBase64, setAudioBase64] = useState<string | null>(null);
  const [audioMime, setAudioMime] = useState<string | null>(null);
  const [anonymous, setAnonymous] = useState(isAnonymousSession);
  const effectiveAnonymous = isAnonymousSession || anonymous;

  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [draft, setDraft] = useState<IntakeDraftResponse | null>(null);
  const [editedTranscript, setEditedTranscript] = useState("");
  const [selectedCategoryId, setSelectedCategoryId] = useState("");
  const [uploadedAttachmentId, setUploadedAttachmentId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastCreated, setLastCreated] = useState<CitizenGrievance | null>(null);

  useEffect(() => {
    let active = true;
    citizenApi
      .getCategories(baseUrl)
      .then((rows) => {
        if (active && Array.isArray(rows)) setCategories(rows);
      })
      .catch(() => {
        // Optional category list fallback handled gracefully on Draft card
      });
    return () => {
      active = false;
    };
  }, [baseUrl]);

  const handlePrepareDraft = async () => {
    const reqSession = getSessionId();
    const activeToken = getActiveToken();
    if (!activeToken || !token) return;
    setBusy(true);
    setError(null);
    setLastCreated(null);
    try {
      let attachmentId: string | null = null;
      let effLat = geoLat;
      let effLng = geoLng;

      if (photoUri) {
        const uploaded = await citizenApi.uploadImage(
          baseUrl,
          activeToken,
          photoUri,
          photoMime || "image/jpeg",
          effectiveAnonymous
        );
        if (!isSessionCurrent(reqSession)) return;
        attachmentId = uploaded.attachment_id;
      }
      setUploadedAttachmentId(attachmentId);

      const res = await citizenApi.createIntakeDraft(baseUrl, activeToken, {
        complaint_text: text,
        language,
        taluka,
        locality,
        geo_lat: effLat,
        geo_lng: effLng,
        attachment_id: attachmentId,
        audio_base64: audioBase64,
        audio_mime_type: audioMime,
        anonymous: effectiveAnonymous,
      });
      if (!isSessionCurrent(reqSession)) return;
      setDraft(res);
      setEditedTranscript(res.transcript_text || text);
      setSelectedCategoryId(res.suggested_category_id);
    } catch (err) {
      if (!isSessionCurrent(reqSession)) return;
      setError(err instanceof Error ? err.message : "Failed to prepare draft");
    } finally {
      if (isSessionCurrent(reqSession)) {
        setBusy(false);
      }
    }
  };

  const handleConfirmSubmit = async () => {
    const reqSession = getSessionId();
    const activeToken = getActiveToken();
    if (!activeToken || !token || !draft) return;
    const finalTranscript = editedTranscript.trim() || draft.transcript_text || text;
    if (finalTranscript.length < 5) {
      setError("Please type or edit at least 5 characters describing the issue before submitting.");
      return;
    }
    const chosenCatId = selectedCategoryId || draft.suggested_category_id;
    const chosenCat = categories.find((c) => c.category_id === chosenCatId);
    const transcriptChanged = finalTranscript !== (draft.transcript_text || "").trim();
    const forceHide = Boolean(effectiveAnonymous || draft.identity_hiding_preview || chosenCat?.identity_hiding);

    setBusy(true);
    setError(null);
    try {
      const created = await citizenApi.submitConfirmedGrievance(baseUrl, activeToken, {
        raw_complaint_text: finalTranscript,
        english_complaint_text: transcriptChanged ? finalTranscript : draft.english_complaint_text,
        original_language: draft.detected_language || language,
        category_id: chosenCatId,
        broad_location_taluka: draft.broad_location_taluka,
        broad_location_locality: draft.broad_location_locality,
        geo_lat: draft.geo_lat,
        geo_lng: draft.geo_lng,
        attachment_id: uploadedAttachmentId,
        ai_image_assessment: draft.ai_image_assessment,
        audio_base64: audioBase64,
        audio_mime_type: audioMime,
        sentiment: draft.sentiment,
        confidence_score: draft.confidence_score,
        draft_token: draft.draft_token,
        anonymous: forceHide,
        citizen_name: effectiveAnonymous ? undefined : citizenName || undefined,
        citizen_phone: effectiveAnonymous ? undefined : citizenPhone || undefined,
        confirmed_by_citizen: true,
      });
      if (!isSessionCurrent(reqSession)) return;
      setLastCreated(created);
      setDraft(null);
      setText("");
      setPhotoUri(null);
      setAudioBase64(null);
      setUploadedAttachmentId(null);
      onSubmitted(created);
    } catch (err) {
      if (!isSessionCurrent(reqSession)) return;
      setError(err instanceof Error ? err.message : "Submission failed");
    } finally {
      if (isSessionCurrent(reqSession)) {
        setBusy(false);
      }
    }
  };

  return (
    <ScrollView style={styles.scroll} contentContainerStyle={styles.content}>
      <LanguageSelector value={language} onChange={onChangeLanguage} />

      {lastCreated ? (
        <View style={styles.successCard}>
          <Text style={styles.successTitle}>
            Submitted: {lastCreated.grievance_id}
          </Text>
          <Text style={styles.successText}>
            Status: {lastCreated.status} · Department: {lastCreated.department_id} · SLA:{" "}
            {lastCreated.sla_days}d
          </Text>
          {lastCreated.identity_hiding ? (
            <Text style={styles.privacyTag}>
              Identity Protected ({lastCreated.anonymized_alias}) · Human Review Enforced
            </Text>
          ) : null}
          {renderTtsButton
            ? renderTtsButton(
                `Ticket ${lastCreated.grievance_id} submitted. Current status is ${lastCreated.status}.`,
                language
              )
            : null}
        </View>
      ) : null}

      {!draft ? (
        <View style={styles.card}>
          <Text style={styles.title}>{t.promptTitle}</Text>
          <TextInput
            multiline
            numberOfLines={4}
            value={text}
            onChangeText={setText}
            placeholder={t.placeholder}
            style={styles.textarea}
          />

          <VoiceRecorder
            hasAudio={Boolean(audioBase64)}
            onAudioCaptured={(b64, mime) => {
              setAudioBase64(b64);
              setAudioMime(mime);
            }}
            onClearAudio={() => {
              setAudioBase64(null);
              setAudioMime(null);
            }}
          />

          <EvidencePicker
            taluka={taluka}
            onChangeTaluka={setTaluka}
            locality={locality}
            onChangeLocality={setLocality}
            geoLat={geoLat}
            geoLng={geoLng}
            onChangeGeo={(lat, lng) => {
              setGeoLat(lat);
              setGeoLng(lng);
            }}
            photoUri={photoUri}
            onChangePhoto={(uri, mime) => {
              setPhotoUri(uri);
              setPhotoMime(mime);
              setUploadedAttachmentId(null);
            }}
            hideIdentity={effectiveAnonymous}
          />

          <View style={styles.switchRow}>
            <Text style={styles.switchLabel}>{t.anonymousToggle}</Text>
            <Switch
              value={effectiveAnonymous}
              disabled={isAnonymousSession}
              onValueChange={(val) => {
                if (!isAnonymousSession) setAnonymous(val);
              }}
              trackColor={{ false: "#cbd5e1", true: "#93c5fd" }}
              thumbColor={effectiveAnonymous ? "#2563eb" : "#f8fafc"}
            />
          </View>

          {error ? <Text style={styles.error}>{error}</Text> : null}

          <TouchableOpacity
            disabled={busy}
            onPress={() => void handlePrepareDraft()}
            style={[styles.primaryBtn, busy && styles.disabledBtn]}
          >
            <Text style={styles.primaryBtnText}>
              {busy ? t.analyzing : t.analyzeBtn}
            </Text>
          </TouchableOpacity>
        </View>
      ) : (
        <View style={styles.card}>
          <Text style={styles.title}>{t.confirmCardTitle}</Text>

          <View style={styles.draftBox}>
            <Text style={styles.bold}>Transcript (Edit if voice heard wrong):</Text>
            <TextInput
              multiline
              numberOfLines={3}
              value={editedTranscript}
              onChangeText={setEditedTranscript}
              style={styles.draftInput}
            />

            <Text style={styles.draftRow}>
              <Text style={styles.bold}>Category: </Text>
              {(categories.find((c) => c.category_id === selectedCategoryId)?.category_id || draft.suggested_category_id)} —{" "}
              {(categories.find((c) => c.category_id === selectedCategoryId)?.subcategory || draft.suggested_subcategory)}
            </Text>

            {categories.length > 0 ? (
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.chipRow}
              >
                {categories.map((cat) => {
                  const active = (selectedCategoryId || draft.suggested_category_id) === cat.category_id;
                  return (
                    <TouchableOpacity
                      key={cat.category_id}
                      onPress={() => setSelectedCategoryId(cat.category_id)}
                      style={[styles.catChip, active && styles.catChipActive]}
                    >
                      <Text style={[styles.catChipText, active && styles.catChipTextActive]}>
                        {cat.category_id}: {cat.subcategory}
                      </Text>
                    </TouchableOpacity>
                  );
                })}
              </ScrollView>
            ) : null}

            <Text style={styles.draftRow}>
              <Text style={styles.bold}>Location: </Text>
              {draft.broad_location_locality}, {draft.broad_location_taluka}
            </Text>
            <Text style={styles.draftRow}>
              <Text style={styles.bold}>Urgency & Confidence: </Text>
              {draft.urgency} · {(draft.confidence_score * 100).toFixed(0)}%
            </Text>
            <Text style={styles.draftRow}>
              <Text style={styles.bold}>Summary: </Text>
              {draft.ai_summary}
            </Text>
            <Text style={styles.draftRow}>
              <Text style={styles.bold}>English Normalized: </Text>
              {draft.english_complaint_text}
            </Text>
            {draft.ai_image_assessment ? (
              <Text style={styles.draftRow}>{draft.ai_image_assessment}</Text>
            ) : null}
            {draft.missing_details.length > 0 ? (
              <Text style={styles.missingText}>
                Missing details suggested: {draft.missing_details.join("; ")}
              </Text>
            ) : null}
            {draft.requires_human_review_preview ||
            categories.find((c) => c.category_id === selectedCategoryId)?.sensitive ? (
              <Text style={styles.privacyTag}>
                Policy Note: Sensitive / human-review category (auto-close disabled).
              </Text>
            ) : null}
            <Text style={styles.disclaimer}>{draft.advisory_disclaimer}</Text>
          </View>

          {renderTtsButton ? (
            renderTtsButton(
              `Draft ready. Category ${draft.suggested_subcategory}. Location ${draft.broad_location_locality}, ${draft.broad_location_taluka}.`,
              language
            )
          ) : (
            <TtsPlayButton
              text={`Draft ready. Category ${draft.suggested_subcategory}. Location ${draft.broad_location_locality}, ${draft.broad_location_taluka}.`}
              language={language}
            />
          )}

          {error ? <Text style={styles.error}>{error}</Text> : null}

          <View style={styles.actions}>
            <TouchableOpacity
              disabled={busy}
              onPress={() => setDraft(null)}
              style={styles.secondaryBtn}
            >
              <Text style={styles.secondaryBtnText}>{t.editBtn}</Text>
            </TouchableOpacity>
            <TouchableOpacity
              disabled={busy}
              onPress={() => void handleConfirmSubmit()}
              style={[styles.confirmBtn, busy && styles.disabledBtn]}
            >
              <Text style={styles.primaryBtnText}>
                {busy ? "Submitting..." : t.confirmSubmitBtn}
              </Text>
            </TouchableOpacity>
          </View>
        </View>
      )}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  scroll: { flex: 1 },
  content: { padding: 8, paddingBottom: 32 },
  card: {
    backgroundColor: "#ffffff",
    borderRadius: 14,
    borderWidth: 1,
    borderColor: "#dbeafe",
    padding: 14,
  },
  title: { fontFamily: citizenHeadingFont, fontSize: 22, fontWeight: "800", color: "#0a0a0a", marginBottom: 8 },
  textarea: {
    borderWidth: 1,
    borderColor: "#cbd5e1",
    borderRadius: 10,
    padding: 10,
    fontFamily: citizenBodyFont,
    fontSize: 16,
    minHeight: 92,
    textAlignVertical: "top",
    color: "#0f172a",
    backgroundColor: "#f8fafc",
  },
  switchRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    marginTop: 12,
    paddingVertical: 6,
    paddingHorizontal: 10,
    borderRadius: 10,
    backgroundColor: "#eff6ff",
    borderWidth: 1,
    borderColor: "#dbeafe",
  },
  switchLabel: { fontFamily: citizenBodyFont, fontSize: 15, fontWeight: "700", color: "#1e3a8a" },
  primaryBtn: {
    marginTop: 14,
    backgroundColor: "#2563eb",
    paddingVertical: 13,
    borderRadius: 10,
    alignItems: "center",
  },
  confirmBtn: {
    flex: 1,
    backgroundColor: "#2563eb",
    paddingVertical: 13,
    borderRadius: 10,
    alignItems: "center",
  },
  secondaryBtn: {
    paddingHorizontal: 16,
    paddingVertical: 13,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#bfdbfe",
    backgroundColor: "#eff6ff",
    alignItems: "center",
  },
  secondaryBtnText: { color: "#1d4ed8", fontFamily: citizenBodyFont, fontWeight: "800", fontSize: 15 },
  primaryBtnText: { color: "#ffffff", fontFamily: citizenBodyFont, fontWeight: "800", fontSize: 15 },
  disabledBtn: { opacity: 0.6 },
  error: { color: "#be123c", fontSize: 12, marginTop: 8 },
  draftBox: {
    backgroundColor: "#eff6ff",
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#bfdbfe",
    padding: 12,
    gap: 6,
  },
  draftInput: {
    borderWidth: 1,
    borderColor: "#93c5fd",
    borderRadius: 8,
    padding: 8,
    backgroundColor: "#ffffff",
    fontFamily: citizenBodyFont,
    fontSize: 15,
    color: "#0f172a",
    minHeight: 64,
    textAlignVertical: "top",
  },
  chipRow: {
    gap: 6,
    paddingVertical: 4,
  },
  catChip: {
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: 999,
    borderWidth: 1,
    borderColor: "#bfdbfe",
    backgroundColor: "#ffffff",
  },
  catChipActive: {
    backgroundColor: "#2563eb",
    borderColor: "#2563eb",
  },
  catChipText: {
    fontFamily: citizenBodyFont,
    fontSize: 12,
    fontWeight: "600",
    color: "#1e3a8a",
  },
  catChipTextActive: {
    color: "#ffffff",
  },
  draftRow: { fontFamily: citizenBodyFont, fontSize: 16, color: "#0a0a0a", lineHeight: 23 },
  bold: { fontWeight: "700", color: "#1e3a8a" },
  missingText: { fontSize: 12, color: "#b45309", marginTop: 4 },
  privacyTag: { fontSize: 12, fontWeight: "700", color: "#be123c", marginTop: 4 },
  disclaimer: { fontSize: 11, color: "#475569", fontStyle: "italic", marginTop: 4 },
  actions: { flexDirection: "row", gap: 10, marginTop: 14 },
  successCard: {
    backgroundColor: "#ecfdf5",
    borderColor: "#a7f3d0",
    borderWidth: 1,
    borderRadius: 12,
    padding: 12,
    marginBottom: 12,
  },
  successTitle: { fontSize: 14, fontWeight: "800", color: "#065f46" },
  successText: { fontSize: 12, color: "#047857", marginTop: 4 },
});
