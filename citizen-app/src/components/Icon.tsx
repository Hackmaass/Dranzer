import React from "react";
import { Image, type ImageSourcePropType } from "react-native";

const ICONS = {
  mic: require("../../assets/icons/mic.png"),
  camera: require("../../assets/icons/camera.png"),
  speaker: require("../../assets/icons/speaker.png"),
  stop: require("../../assets/icons/stop.png"),
  send: require("../../assets/icons/send.png"),
  menu: require("../../assets/icons/menu.png"),
  talk: require("../../assets/icons/talk.png"),
} satisfies Record<string, ImageSourcePropType>;

export type IconName = keyof typeof ICONS;

/** Only a picture. The button around it carries the words for a screen reader. */
export function Icon({ name, size = 24, tint }: { name: IconName; size?: number; tint: string }) {
  return <Image source={ICONS[name]} tintColor={tint} resizeMode="contain" style={{ width: size, height: size }} />;
}
