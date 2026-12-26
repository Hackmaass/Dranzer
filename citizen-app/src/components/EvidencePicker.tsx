import * as ImagePicker from "expo-image-picker";
import * as Location from "expo-location";
import React, { useState } from "react";
import { Image, Platform, Pressable, StyleSheet, Text, TextInput, View } from "react-native";
import { talukaName, talukaNames, type AppLanguage, type Strings } from "../i18n/translations";
import { bodyFont, color, ui } from "../theme";
import { Button, UndoRow } from "./ui";

export interface Place {
  taluka: string;
  locality: string;
  lat: number | null;
  lng: number | null;
}

export interface Photo {
  uri: string;
  mimeType: string;
}

export function PlacePicker({
  place,
  onChange,
  language,
  t,
}: {
  place: Place;
  onChange: (place: Place) => void;
  language: AppLanguage;
  t: Strings;
}) {
  const [open, setOpen] = useState(!place.taluka);
  const [locating, setLocating] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const locate = async () => {
    setNote(null);
    setLocating(true);
    try {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (permission.status !== "granted") throw new Error("denied");
      const { coords } = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      onChange({ ...place, lat: coords.latitude, lng: coords.longitude });
    } catch {
      setNote(t.locationDenied);
    } finally {
      setLocating(false);
    }
  };

  return (
    <View style={styles.section}>
      <View>
        <Text style={ui.label}>{t.taluka}</Text>
        {open ? (
          <View accessibilityRole="radiogroup" accessibilityLabel={t.chooseTaluka} style={styles.options}>
            {talukaNames().map((name) => {
              const active = place.taluka === name;
              return (
                <Pressable
                  key={name}
                  accessibilityRole="radio"
                  accessibilityState={{ checked: active }}
                  aria-checked={active}
                  onPress={() => {
                    onChange({ ...place, taluka: name });
                    setOpen(false);
                  }}
                  style={[styles.option, active && styles.optionActive]}
                >
                  <Text style={[styles.optionText, active && styles.optionTextActive]}>
                    {talukaName(name, language)}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        ) : (
          <View style={styles.chosen}>
            <Text style={[ui.strong, styles.grow]}>{talukaName(place.taluka, language)}</Text>
            <Button
              kind="quiet"
              label={t.change}
              accessibilityLabel={`${t.taluka}: ${t.change}`}
              onPress={() => setOpen(true)}
            />
          </View>
        )}
      </View>

      <View>
        <Text style={ui.label}>{t.locality}</Text>
        <TextInput
          accessibilityLabel={t.locality}
          value={place.locality}
          onChangeText={(locality) => onChange({ ...place, locality })}
          placeholder={t.localityPlaceholder}
          placeholderTextColor={color.muted}
          maxLength={100}
          style={ui.input}
        />
      </View>

      {place.lat !== null ? (
        <View style={styles.chosen}>
          <Text style={[ui.body, styles.grow]}>{t.locationAdded}</Text>
          <Button
            kind="quiet"
            label={t.deleteItem}
            accessibilityLabel={`${t.locationAdded}: ${t.deleteItem}`}
            onPress={() => onChange({ ...place, lat: null, lng: null })}
          />
        </View>
      ) : (
        <Button label={locating ? t.wait : t.useLocation} busy={locating} onPress={() => void locate()} />
      )}
      {note ? <Text style={ui.small}>{note}</Text> : null}
    </View>
  );
}

export function PhotoPicker({
  photo,
  onChange,
  t,
}: {
  photo: Photo | null;
  onChange: (photo: Photo | null) => void;
  t: Strings;
}) {
  const [note, setNote] = useState<string | null>(null);
  const [removed, setRemoved] = useState<Photo | null>(null);

  const pick = async (source: "camera" | "library") => {
    setNote(null);
    setRemoved(null);
    try {
      const permission =
        source === "camera"
          ? await ImagePicker.requestCameraPermissionsAsync()
          : await ImagePicker.requestMediaLibraryPermissionsAsync();
      if (!permission.granted) throw new Error("denied");
      const options: ImagePicker.ImagePickerOptions = { mediaTypes: ["images"], quality: 0.7, exif: false };
      const result =
        source === "camera"
          ? await ImagePicker.launchCameraAsync(options)
          : await ImagePicker.launchImageLibraryAsync(options);
      const asset = result.assets?.[0];
      if (asset) onChange({ uri: asset.uri, mimeType: asset.mimeType || "image/jpeg" });
    } catch {
      setNote(t.photoDenied);
    }
  };

  return (
    <View style={styles.photo}>
      <Text style={ui.strong}>{t.photoTitle}</Text>
      {photo ? (
        <>
          <Image accessibilityLabel={t.photoBefore} source={{ uri: photo.uri }} style={styles.preview} />
          <Button
            label={t.deleteItem}
            accessibilityLabel={`${t.photoBefore}: ${t.deleteItem}`}
            onPress={() => {
              setRemoved(photo);
              onChange(null);
            }}
          />
        </>
      ) : (
        <View style={styles.row}>
          {Platform.OS !== "web" && (
            <Button style={styles.grow} label={t.takePhoto} onPress={() => void pick("camera")} />
          )}
          <Button style={styles.grow} label={t.choosePhoto} onPress={() => void pick("library")} />
        </View>
      )}
      {removed && !photo ? (
        <UndoRow
          text={t.deleted}
          action={t.undo}
          onUndo={() => {
            onChange(removed);
            setRemoved(null);
          }}
        />
      ) : null}
      <Text style={ui.small}>{note || t.photoPrivacy}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  section: { gap: 24 },
  options: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  option: {
    minHeight: 48,
    paddingHorizontal: 16,
    justifyContent: "center",
    borderRadius: 8,
    borderWidth: 1,
    borderColor: color.control,
    backgroundColor: color.surface,
  },
  optionActive: { backgroundColor: color.brand, borderColor: color.brand },
  optionText: { fontFamily: bodyFont, fontSize: 16, lineHeight: 26, color: color.ink },
  optionTextActive: { color: "#FFFFFF", fontWeight: "600" },
  chosen: {
    flexDirection: "row",
    alignItems: "center",
    minHeight: 50,
    paddingLeft: 16,
    borderRadius: 8,
    borderWidth: 1,
    borderColor: color.line,
    backgroundColor: color.surface,
  },
  photo: { gap: 12 },
  preview: { width: "100%", height: 200, borderRadius: 8, backgroundColor: color.line },
  row: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  grow: { flexGrow: 1, flexShrink: 1 },
});
