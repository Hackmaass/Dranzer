import * as ImagePicker from "expo-image-picker";
import React, { useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Image,
  Linking,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
  type LayoutChangeEvent,
  type TextStyle,
} from "react-native";
import type { CategoryItem, ChatMessage } from "../api/client";
import { MicrophoneDenied, startRecording, type Recording } from "../chat/recorder";
import type { Chat, Outgoing, Photo, Saying } from "../chat/useChat";
import { useReader, useTalk } from "../chat/useTalk";
import { useBack } from "../components/Back";
import { Icon, type IconName } from "../components/Icon";
import { ListenButton } from "../components/ListenButton";
import { Stone, Way } from "../components/Milestone";
import { Arrive, Voice } from "../components/motion";
import { Band, KindRound } from "../components/Plate";
import { Button, Fact, Notice } from "../components/ui";
import { errorText, PROBLEMS, stageText, TRANSLATIONS, type AppLanguage, type ProblemName, type Strings } from "../i18n/translations";
import { kindNamed, nameNow } from "../kinds";
import { bodyFont, color, floating, pane, round, tall, ui, WIDE } from "../theme";

const LONGEST_SECONDS = 60;
// In a browser the text box grows with the words. The Android app does that by itself.
const GROWS = Platform.OS === "web" ? ({ fieldSizing: "content" } as unknown as TextStyle) : undefined;

export function ChatScreen({
  chat,
  active,
  language,
  categories,
  onOpenCase,
}: {
  chat: Chat;
  active: boolean;
  language: AppLanguage;
  categories: CategoryItem[];
  onOpenCase: (id: string) => void;
}) {
  const t = TRANSLATIONS[language];
  const talk = useTalk(chat, language);
  const reader = useReader(language);
  const [text, setText] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [choosingPhoto, setChoosingPhoto] = useState(false);
  const [picked, setPicked] = useState<Photo | null>(null); // Nothing is uploaded before the person has chosen what may happen with it.
  const recording = useRef<Recording | null>(null);
  const [seconds, setSeconds] = useState<number | null>(null); // Null: not recording.
  const scroll = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const seen = useRef({ content: 0, view: 0, newest: 0 });
  const { messages, outgoing } = chat;
  // What was here when the chat opened stands still. Only what comes later glides in.
  const old = useRef<Set<string> | null>(null);
  if (messages && !old.current) old.current = new Set(messages.map((message) => message.id));
  const talking = talk.state !== "off";
  const { stop: stopTalking } = talk;
  const { stop: stopReading } = reader;

  const dropRecording = () => {
    recording.current?.cancel();
    recording.current = null;
    setSeconds(null);
  };

  // Leaving the chat frees the microphone and ends the voice.
  useEffect(() => {
    if (active) return;
    stopTalking();
    stopReading();
    dropRecording();
  }, [active, stopTalking, stopReading]);
  useEffect(() => () => recording.current?.cancel(), []);

  const say = (saying: Saying) => {
    setNote(null);
    talk.setProblem(null);
    talk.say(saying);
  };

  const sendText = () => {
    const words = text.trim();
    if (!words) return;
    setText("");
    say({ text: words });
  };

  const finishRecording = async () => {
    const current = recording.current;
    recording.current = null;
    setSeconds(null);
    const clip = await current?.stop().catch(() => null);
    if (clip) say({ clip });
  };

  const record = async () => {
    if (recording.current) return finishRecording();
    stopTalking();
    stopReading();
    setNote(null);
    setSeconds(0);
    try {
      recording.current = await startRecording();
    } catch (error) {
      setSeconds(null);
      setNote(error instanceof MicrophoneDenied ? t.micDenied : t.micFailed);
    }
  };

  const isRecording = seconds !== null;
  useBack(active && (picked !== null || choosingPhoto || isRecording || talking), () => {
    if (picked) setPicked(null);
    else if (choosingPhoto) setChoosingPhoto(false);
    else if (isRecording) dropRecording();
    else stopTalking();
  });
  useEffect(() => {
    if (!isRecording) return;
    const timer = setInterval(() => {
      const length = recording.current?.seconds() ?? 0;
      setSeconds(Math.floor(length));
      if (length >= LONGEST_SECONDS) void finishRecording();
    }, 250);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isRecording]);

  const pickPhoto = async (camera: boolean) => {
    setChoosingPhoto(false);
    setNote(null);
    try {
      if (Platform.OS !== "web") {
        const permission = camera
          ? await ImagePicker.requestCameraPermissionsAsync()
          : await ImagePicker.requestMediaLibraryPermissionsAsync();
        if (!permission.granted) return setNote(t.photoDenied);
      }
      const options: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 0.6, exif: false };
      const result = camera ? await ImagePicker.launchCameraAsync(options) : await ImagePicker.launchImageLibraryAsync(options);
      const asset = result.assets?.[0];
      if (asset) setPicked({ uri: asset.uri, mimeType: asset.mimeType || "image/jpeg" });
    } catch {
      setNote(t.photoDenied);
    }
  };

  /** Show the end of the chat. When the newest message is longer than the screen, show where it begins. */
  const follow = (change: Partial<typeof seen.current>) => {
    Object.assign(seen.current, change);
    const end = () => {
      const { content, view, newest } = seen.current;
      scroll.current?.scrollTo({ y: Math.max(0, Math.min(content - view, newest - 16)), animated: false });
    };
    end();
    // Android tells the new size before it can scroll there, and stops at the old end. With the keyboard open that hid the buttons.
    if (Platform.OS !== "web") setTimeout(end, 80);
  };
  const isNewest = (index: number) => index === (messages?.length ?? 0) + outgoing.length - 1;
  const follows = (index: number) =>
    isNewest(index) ? (event: LayoutChangeEvent) => follow({ newest: event.nativeEvent.layout.y }) : undefined;

  // Nobody has said anything yet: the greeting is the title of the page.
  const first = messages?.length === 1 && !outgoing.length && messages[0].from === "helper" && !messages[0].buttons.length ? messages[0] : null;
  const title = first ? first.text.lastIndexOf("?") + 1 || first.text.length : 0;

  const { width, height } = useWindowDimensions();
  const wide = width >= WIDE;
  const low = height < 950; // On a laptop the common problems still have to stand above the text field.
  const column = { maxWidth: !wide ? 720 : first ? 1160 : 860 };

  const busyMic = talking || seconds !== null;
  const actions = (big: boolean) => (
    <>
      <Action big={big} icon="mic" label={t.speak} main disabled={busyMic} onPress={() => void record()} />
      <Action
        big={big}
        icon="talk"
        label={t.talk}
        disabled={busyMic}
        onPress={() => {
          reader.stop();
          talk.start();
        }}
      />
    </>
  );
  // A phone's browser offers the camera itself.
  const sendPhoto = (describe: boolean) => {
    if (picked) say({ photo: { ...picked, describe } });
    setPicked(null);
  };
  const photoAction = (big: boolean) => (
    <Action big={big} icon="camera" label={t.photo} disabled={busyMic} onPress={() => (Platform.OS === "web" ? void pickPhoto(false) : setChoosingPhoto(true))} />
  );

  const problem = note ?? (talk.problem ? t[talk.problem] : reader.silent ? t.noVoice : null);

  return (
    <View style={styles.fill}>
      <ScrollView
        ref={scroll}
        style={styles.fill}
        contentContainerStyle={first ? [styles.start, wide && styles.startWide] : [styles.messages, column]}
        keyboardShouldPersistTaps="handled"
        accessibilityLiveRegion="polite"
        onLayout={(event) => follow({ view: event.nativeEvent.layout.height })}
        onContentSizeChange={(_, content) => follow({ content })}
      >
        {!messages ? <ActivityIndicator accessibilityLabel={t.updating} color={color.ink} size="large" /> : null}
        {first ? (
          <Band turn width={column.maxWidth}>
            <View style={wide && [styles.helloWide, low && styles.helloLow]}>
            <View style={[styles.hello, wide && styles.fill]}>
            <Text style={styles.helloText}>
              <Text accessibilityRole="header" maxFontSizeMultiplier={1.2} style={[styles.helloTitle, tall(wide ? (low ? 64 : 88) : 36)]}>{first.text.slice(0, title)}</Text>
              {`\n${first.text.slice(title).trim()}`}
            </Text>
            <View style={styles.bigActions}>
              {actions(true)}
              {photoAction(true)}
              {wide ? null : <Action big icon={reader.reading === first.id ? "stop" : "speaker"} label={reader.reading === first.id ? t.stopPlay : t.listen} disabled={busyMic} onPress={() => void reader.read(first.id, first.say || first.text)} />}
            </View>
            {wide ? <ListenButton on={reader.reading === first.id} onPress={() => void reader.read(first.id, first.say || first.text)} t={t} /> : null}
            </View>
            {wide ? <Image aria-hidden source={require("../../assets/district.webp")} resizeMode="contain" style={[styles.district, low && styles.districtLow]} /> : null}
            </View>
          </Band>
        ) : null}
        {(first ? [] : messages)?.map((message, index) => (
          <View key={message.id} onLayout={follows(index)}>
            <Bubble
              isNew={!old.current?.has(message.id)}
              message={message}
              photo={chat.photos[message.id]}
              last={isNewest(index)}
              t={t}
              language={language}
              categories={categories}
              reading={reader.reading === message.id}
              onListen={() => {
                stopTalking();
                void reader.read(message.id, message.say || message.text);
              }}
              onButton={(id, label) => say({ button: id, label })}
              onOpenCase={onOpenCase}
            />
          </View>
        ))}
        {messages && !outgoing.length && !messages.some((message) => message.from === "me") ? (
          <View style={[styles.common, first && [styles.middle, styles.under1, column]]}>
            <Text style={ui.h2}>{t.common}</Text>
            <View style={styles.tiles}>
              {(Object.keys(PROBLEMS) as ProblemName[]).map((name) => {
                const [label, sentence] = PROBLEMS[name][language];
                return (
                  <Pressable
                    key={name}
                    accessibilityRole="button"
                    accessibilityLabel={label}
                    onPress={() => say({ text: sentence })}
                    style={({ pressed }) => [styles.tile, wide && styles.tileWide, wide && low && styles.tileLow, pressed && styles.pressed]}
                  >
                    <KindRound icon={name} />
                    <Text style={styles.tileText}>{label}</Text>
                  </Pressable>
                );
              })}
            </View>
          </View>
        ) : null}
        {outgoing.map((item, index) => (
          <View key={item.id} onLayout={follows((messages?.length ?? 0) + index)} style={styles.pending}>
            <Pending
              item={item}
              language={language}
              t={t}
              onAgain={() => chat.tryAgain(item)}
              onRemove={() => chat.remove(item)}
            />
          </View>
        ))}
      </ScrollView>

      <View style={styles.dock}>
        <View style={[styles.bottom, column]}>
          {problem ? <Notice tone="attention">{problem}</Notice> : null}
          {talking ? (
            <>
              <View style={styles.talkRow}>
                <View style={styles.round}>
                  <Icon name={talk.state === "speaking" ? "speaker" : "mic"} size={30} tint={color.ink} />
                </View>
                <Text accessibilityLiveRegion="polite" style={styles.talkState}>
                  {talk.state === "off" ? "" : t[talk.state]}
                </Text>
                {talk.state === "listening" ? <Voice level={talk.level} tint={color.paint} /> : null}
              </View>
              <Button label={t.talkStop} onPress={stopTalking} style={styles.talkStop} />
            </>
          ) : isRecording ? (
            <>
              <View style={styles.recording}>
                <View style={styles.dot} />
                <Text style={[ui.strong, styles.shrink]}>{t.recording}</Text>
                <Voice level={() => recording.current?.level() ?? -160} tint={color.paint} />
                <Text style={styles.time}>0:{String(Math.min(seconds, 59)).padStart(2, "0")}</Text>
              </View>
              <View style={styles.row}>
                <Button kind="quiet" label={t.cancel} onPress={dropRecording} style={styles.tall} />
                <Button kind="primary" label={t.sendVoice} onPress={() => void finishRecording()} style={[styles.fill, styles.tall]} />
              </View>
            </>
          ) : picked ? (
            <View accessibilityLiveRegion="polite" style={styles.picked}>
              <View style={styles.row}>
                <Image accessibilityLabel={t.photoBefore} source={{ uri: picked.uri }} style={styles.pickedPhoto} />
                <View style={[styles.fill, styles.shrink]}>
                  <Text style={ui.strong}>{t.photoAsk}</Text>
                  <Text style={ui.small}>{t.photoAskNote}</Text>
                </View>
              </View>
              <Button kind="primary" label={t.photoProof} onPress={() => sendPhoto(false)} />
              <View style={styles.row}>
                <Button label={t.photoDescribe} onPress={() => sendPhoto(true)} style={styles.fill} />
                <Button kind="quiet" label={t.photoRemove} onPress={() => setPicked(null)} />
              </View>
            </View>
          ) : choosingPhoto ? (
            <View style={styles.row}>
              <Button label={t.takePhoto} onPress={() => void pickPhoto(true)} style={[styles.fill, styles.tall]} />
              <Button label={t.choosePhoto} onPress={() => void pickPhoto(false)} style={[styles.fill, styles.tall]} />
              <Button kind="quiet" label={t.cancel} onPress={() => setChoosingPhoto(false)} style={styles.tall} />
            </View>
          ) : (
            <>
              <View style={[styles.row, styles.tools]}>
                {first || text.trim() ? null : photoAction(false)}
                <TextInput
                  accessibilityLabel={t.typeHere}
                  value={text}
                  onChangeText={setText}
                  placeholder={t.typeHere}
                  placeholderTextColor={color.muted}
                  multiline
                  rows={Platform.OS === "web" ? 1 : undefined}
                  maxLength={2000}
                  submitBehavior="submit"
                  onSubmitEditing={sendText}
                  onKeyPress={(event) => {
                    // A browser would begin a new line. While a word is still being put together, Enter belongs to that word.
                    const key = event.nativeEvent as unknown as KeyboardEvent;
                    if (Platform.OS !== "web" || key.key !== "Enter" || key.shiftKey || key.isComposing) return;
                    event.preventDefault();
                    sendText();
                  }}
                  style={[ui.input, styles.input, GROWS]}
                />
                {text.trim() ? (
                  <Pressable accessibilityRole="button" accessibilityLabel={t.sendVoice} onPress={sendText} style={styles.send}>
                    <Icon name="send" size={24} tint={color.onPaint} />
                  </Pressable>
                ) : first ? null : (
                  actions(false)
                )}
              </View>
            </>
          )}
        </View>
      </View>
    </View>
  );
}

/** Large on the gold of the first screen, small beside the text field later. */
function Action({ icon, label, onPress, big, main = false, disabled }: { icon: IconName; label: string; onPress: () => void; big: boolean; main?: boolean; disabled: boolean }) {
  const tint = main || big ? color.ink : color.paint;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [
        styles.action,
        big && styles.actionBig,
        main && (big ? styles.mainBig : styles.main),
        main ? (big ? styles.black : styles.gold) : big && styles.outlined,
        pressed && styles.pushed,
      ]}
    >
      {main && big ? null : <Icon name={icon} size={24} tint={tint} />}
      {/* Beside the text field a picture is enough. With words under them there was no room left to write. */}
      {!big ? null : <Text maxFontSizeMultiplier={big ? 1.3 : 1.1} style={[styles.actionText, big && styles.actionTextBig, main && big && styles.mainText, { color: main && big ? color.onPaint : color.ink }]}>{label}</Text>}
      {main && big ? <View style={styles.sun}><Icon name={icon} size={40} tint={color.ink} /></View> : null}
    </Pressable>
  );
}

/** The question whether it is fixed can wait for days, so its answers follow the language that is chosen now. The words are those of data/chat_words.json. */
const ANSWERS: Record<string, Record<AppLanguage, string>> = {
  fixed: { mr: "हो, झालं", hi: "हाँ, हो गया", en: "Yes, it is fixed" },
  not_fixed: { mr: "नाही, अजून तसंच आहे", hi: "नहीं, अभी भी वैसा ही है", en: "No, not fixed" },
  helped: { mr: "हो, उपयोग झाला", hi: "हाँ, मदद मिली", en: "Yes, it helped" },
  not_helped: { mr: "नाही, अधिकाऱ्यांना विचारा", hi: "नहीं, अधिकारी से पूछिए", en: "No, ask an officer" },
};
const labelNow = (button: { id: string; label: string }, language: AppLanguage) => ANSWERS[button.id.split(":")[0]]?.[language] ?? button.label;

function Bubble({
  isNew,
  message,
  photo,
  last,
  t,
  language,
  categories,
  reading,
  onListen,
  onButton,
  onOpenCase,
}: {
  isNew: boolean;
  message: ChatMessage;
  photo?: string;
  last: boolean;
  t: Strings;
  language: AppLanguage;
  categories: CategoryItem[];
  reading: boolean;
  onListen: () => void;
  onButton: (id: string, label: string) => void;
  onOpenCase: (id: string) => void;
}) {
  if (message.from === "me") {
    return (
      <View style={[styles.bubble, styles.mine]}>
        {photo ? <Image accessibilityLabel={t.photoBefore} source={{ uri: photo }} style={styles.photo} /> : null}
        {message.text ? <Text style={[styles.words, styles.onInk]}>{message.text}</Text> : null}
        {message.photo && !photo ? <Text style={[ui.small, styles.onInk]}>{t.photo}</Text> : null}
        {message.voice ? <Text style={[ui.small, styles.onInk]}>{t.voiceMessage}</Text> : null}
      </View>
    );
  }
  const { draft, case: item } = message;
  return (
    <Arrive on={isNew} y={14} style={styles.helper}>
      <View style={[styles.bubble, styles.theirs]}>
        <Text style={styles.words}>{message.text}</Text>
        {message.help.map((help) => (
          <Pressable
            key={help.number}
            accessibilityRole="button"
            onPress={() => void Linking.openURL(`tel:${help.number}`)}
            style={styles.help}
          >
            <Text style={styles.helpText}>{help.label}</Text>
          </Pressable>
        ))}
        <View style={styles.under}>
          <ListenButton on={reading} onPress={onListen} t={t} />
        </View>
      </View>
      {draft ? (
        <View style={styles.card}>
          <View style={styles.beside}>
            {draft.kind ? <KindRound icon={kindNamed(draft.kind, categories)} /> : null}
            <View style={styles.cardWords}>
              <Text style={ui.small}>{t.cardWhat}</Text>
              <Text style={ui.h2}>{draft.what}</Text>
            </View>
          </View>
          <View>
            <Fact label={t.cardKind} value={draft.kind ? nameNow(draft.kind, language, categories) : ""} />
            <Fact label={t.cardPlace} value={[draft.place, draft.taluka].filter(Boolean).join(", ")} />
            <Fact label={t.cardSince} value={draft.since} />
            <Fact label={t.cardUrgency} value={draft.urgency ? t[`urgency${draft.urgency}`] : ""} />
            <Fact label={t.cardMissing} value={(draft.missing ?? []).map((name) => t[`missing_${name}`]).join(", ")} />
            <Fact label={t.cardSent} value={draft.sent ?? ""} />
            <Fact label={t.cardPhoto} value={draft.photo ? t.cardPhotoYes : ""} />
            <Fact label={t.cardName} value={draft.name_hidden ? t.cardNameHidden : ""} />
          </View>
        </View>
      ) : null}
      {item ? (
        <View style={styles.card}>
          <View style={styles.beside}>
            {item.due_at ? <Stone stage={item.stage} due={item.due_at} t={t} /> : null}
            <View style={styles.cardWords}>
              <Text style={ui.h2}>{nameNow(item.service, language, categories)}</Text>
              <Text style={ui.small}>{item.grievance_id}</Text>
            </View>
            <KindRound icon={kindNamed(item.service, categories)} size={44} />
          </View>
          <Way stage={item.stage} t={t} named />
          {item.stage === "closed" || item.stage === "fixed" ? null : <Fact label={t.targetDate} value={item.due} />}
          <Button label={t.seeMore} onPress={() => onOpenCase(item.grievance_id)} />
        </View>
      ) : null}
      {last && message.buttons.length ? (
        <View style={styles.choices}>
          {message.buttons.map((button) => (
            <Button
              key={button.id}
              kind={/^(yes$|fixed:|helped:)/.test(button.id) ? "primary" : "plain"}
              label={labelNow(button, language)}
              onPress={() => onButton(button.id, labelNow(button, language))}
            />
          ))}
        </View>
      ) : null}
    </Arrive>
  );
}

function Pending({
  item,
  language,
  t,
  onAgain,
  onRemove,
}: {
  item: Outgoing;
  language: AppLanguage;
  t: Strings;
  onAgain: () => void;
  onRemove: () => void;
}) {
  const words = item.text || item.label || (item.clip ? t.voiceMessage : "");
  const busy = item.state === "sending" || item.state === "locating";
  return (
    <>
      {words || item.photo ? (
        <View style={[styles.bubble, styles.mine]}>
          {item.photo ? <Image accessibilityLabel={t.photoBefore} source={{ uri: item.photo.uri }} style={styles.photo} /> : null}
          {words ? <Text style={[styles.words, styles.onInk]}>{words}</Text> : null}
        </View>
      ) : null}
      {item.state === "failed" ? (
        <View style={styles.failed}>
          <Notice tone="attention">{`${t.notSent} ${errorText(item.error, language)}`}</Notice>
          <View style={styles.row}>
            <Button label={t.again} onPress={onAgain} />
            <Button kind="quiet" label={t.deleteItem} onPress={onRemove} />
          </View>
        </View>
      ) : item.state === "confirm" ? (
        <View style={styles.failed}>
          <Notice tone="attention">{t.placeAsk}</Notice>
          <View style={styles.row}>
            <Button label={t.placeSend} onPress={onAgain} />
            <Button kind="quiet" label={t.deleteItem} onPress={onRemove} />
          </View>
        </View>
      ) : (
        <View accessibilityLiveRegion="polite" style={styles.waiting}>
          {busy ? <ActivityIndicator color={color.ink} /> : null}
          <Text style={ui.small}>{item.state === "waiting" ? (item.saved ? t.waitingSaved : t.waiting) : item.state === "locating" ? t.locating : t.thinking}</Text>
        </View>
      )}
    </>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  messages: { width: "100%", maxWidth: 720, alignSelf: "center", paddingHorizontal: 16, paddingTop: 4, paddingBottom: 16, gap: 16 },
  start: { paddingHorizontal: 16, paddingBottom: 16 },
  bubble: { maxWidth: "88%", borderRadius: round.card, paddingHorizontal: 16, paddingVertical: 12, gap: 8 },
  mine: { alignSelf: "flex-end", backgroundColor: color.paint, borderBottomRightRadius: 6 },
  onInk: { color: color.onPaint },
  theirs: { ...pane, alignSelf: "flex-start", borderBottomLeftRadius: 6, paddingBottom: 0 },
  helper: { gap: 12 },
  under: { flexDirection: "row", alignItems: "center", gap: 16 },
  words: { fontFamily: bodyFont, fontSize: 18, lineHeight: 29, color: color.ink },
  picked: { gap: 10 },
  pickedPhoto: { width: 96, height: 96, borderRadius: 14, backgroundColor: color.line },
  photo: { width: 200, height: 150, borderRadius: 14, backgroundColor: color.line },
  card: { ...pane, padding: 18, gap: 14 },
  middle: { width: "100%", maxWidth: 720, alignSelf: "center" },
  helloText: { fontFamily: bodyFont, fontSize: 18, lineHeight: 29, color: color.ink },
  helloTitle: { color: color.ink },
  hello: { gap: 12 },
  helloWide: { flexDirection: "row", alignItems: "center", gap: 40, paddingLeft: 26, paddingVertical: 18 },
  district: { width: 380, height: 457 },
  districtLow: { width: 290, height: 349 },
  helloLow: { paddingVertical: 0 },
  startWide: { flexGrow: 1, justifyContent: "center", paddingTop: 24, paddingHorizontal: 24 },
  tileLow: { minHeight: 104, padding: 12 },
  tileWide: { flexBasis: "14%", minHeight: 136, padding: 16 },
  under1: { paddingTop: 24 },
  beside: { flexDirection: "row", alignItems: "center", gap: 14 },
  cardWords: { flex: 1, gap: 2 },
  common: { gap: 10 },
  tiles: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  tile: { ...pane, flexGrow: 1, flexBasis: "30%", minWidth: 96, minHeight: 104, justifyContent: "space-between", gap: 8, padding: 12 },
  tileText: { fontFamily: bodyFont, fontSize: 16, lineHeight: 22, fontWeight: "600", color: color.ink },
  pressed: { backgroundColor: color.amberTint, transform: [{ scale: 0.98 }] },
  pushed: { opacity: 0.9, transform: [{ scale: 0.98 }] },
  choices: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  help: { minHeight: 56, borderRadius: round.pill, backgroundColor: color.red, justifyContent: "center", alignItems: "center", paddingHorizontal: 16, paddingVertical: 8 },
  helpText: { fontFamily: bodyFont, fontSize: 18, lineHeight: 28, fontWeight: "600", color: color.surface, textAlign: "center" },
  pending: { gap: 16 },
  waiting: { flexDirection: "row", alignItems: "center", gap: 8 },
  failed: { gap: 8 },
  dock: { paddingHorizontal: 8, paddingBottom: 8 },
  bottom: { width: "100%", maxWidth: 720, alignSelf: "center", borderRadius: round.pane + 4, backgroundColor: color.surface, boxShadow: floating, padding: 8, gap: 10 },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  /** On a narrow phone the hint in the text field still has to stand on one line. */
  tools: { gap: 4 },
  input: { flex: 1, minWidth: 0, borderRadius: 26, paddingHorizontal: 14, maxHeight: 120, fontSize: 18, lineHeight: 26, paddingVertical: 12, outlineColor: color.paint },
  send: { width: 52, height: 52, borderRadius: 26, backgroundColor: color.ink, alignItems: "center", justifyContent: "center" },
  bigActions: { flexDirection: "row", flexWrap: "wrap", gap: 10, marginTop: 8 },
  action: { width: 48, minHeight: 52, alignItems: "center", justifyContent: "center", gap: 2, borderRadius: 24 },
  actionBig: { width: "auto", flexGrow: 1, flexBasis: 88, minHeight: 72, borderRadius: 24, gap: 4, paddingHorizontal: 6, paddingVertical: 8 },
  main: { width: 52, borderRadius: 26 },
  mainBig: { flexBasis: "100%", flexDirection: "row", minHeight: 80, borderRadius: 40, justifyContent: "space-between", paddingLeft: 28, paddingRight: 8 },
  black: { backgroundColor: color.ink },
  sun: { width: 64, height: 64, borderRadius: 32, alignItems: "center", justifyContent: "center", backgroundColor: color.yellow },
  gold: { backgroundColor: color.yellow },
  outlined: { borderWidth: 1, borderColor: color.ink },
  actionText: { fontFamily: bodyFont, fontSize: 13, lineHeight: 17, fontWeight: "600", textAlign: "center" },
  actionTextBig: { flexShrink: 1, fontSize: 15, lineHeight: 20 },
  mainText: { fontSize: 28, lineHeight: 38, fontWeight: "700" },
  recording: { flexDirection: "row", alignItems: "center", gap: 12, minHeight: 56, paddingHorizontal: 6 },
  shrink: { flexShrink: 1 },
  round: { width: 56, height: 56, borderRadius: 28, alignItems: "center", justifyContent: "center", backgroundColor: color.yellow },
  dot: { width: 14, height: 14, borderRadius: 7, backgroundColor: color.red },
  time: { marginLeft: "auto", fontFamily: bodyFont, fontSize: 28, lineHeight: 36, fontWeight: "700", color: color.ink, fontVariant: ["tabular-nums"] },
  tall: { minHeight: 64 },
  talkRow: { flexDirection: "row", alignItems: "center", gap: 16, padding: 4 },
  talkState: { flex: 1, fontFamily: bodyFont, fontSize: 22, lineHeight: 32, fontWeight: "700", color: color.ink },
  talkStop: { minHeight: 64 },
});
