import React from "react";
import { Image, type ImageSourcePropType } from "react-native";

// Lucide (ISC licence), drawn once as pictures so that the app needs no drawing library.
const ICONS = {
  mic: require("../../assets/icons/mic.png"),
  camera: require("../../assets/icons/camera.png"),
  speaker: require("../../assets/icons/speaker.png"),
  stop: require("../../assets/icons/stop.png"),
  send: require("../../assets/icons/send.png"),
  menu: require("../../assets/icons/menu.png"),
  talk: require("../../assets/icons/talk.png"),
  water: require("../../assets/icons/water.png"),
  light: require("../../assets/icons/light.png"),
  road: require("../../assets/icons/road.png"),
  garbage: require("../../assets/icons/garbage.png"),
  drain: require("../../assets/icons/drain.png"),
  power: require("../../assets/icons/power.png"),
  health: require("../../assets/icons/health.png"),
  office: require("../../assets/icons/office.png"),
  safe: require("../../assets/icons/safe.png"),
  school: require("../../assets/icons/school.png"),
  bus: require("../../assets/icons/bus.png"),
  farm: require("../../assets/icons/farm.png"),
  park: require("../../assets/icons/park.png"),
  food: require("../../assets/icons/food.png"),
  storm: require("../../assets/icons/storm.png"),
  animal: require("../../assets/icons/animal.png"),
  welfare: require("../../assets/icons/welfare.png"),
  siren: require("../../assets/icons/siren.png"),
  check: require("../../assets/icons/check.png"),
  next: require("../../assets/icons/next.png"),
  back: require("../../assets/icons/back.png"),
  chat: require("../../assets/icons/chat.png"),
  list: require("../../assets/icons/list.png"),
  scheme: require("../../assets/icons/scheme.png"),
  person: require("../../assets/icons/person.png"),
  search: require("../../assets/icons/search.png"),
  home: require("../../assets/icons/home.png"),
  money: require("../../assets/icons/money.png"),
  elder: require("../../assets/icons/elder.png"),
  baby: require("../../assets/icons/baby.png"),
  sun: require("../../assets/icons/sun.png"),
  tools: require("../../assets/icons/tools.png"),
  shop: require("../../assets/icons/shop.png"),
  close: require("../../assets/icons/close.png"),
  link: require("../../assets/icons/link.png"),
  lock: require("../../assets/icons/lock.png"),
  save: require("../../assets/icons/save.png"),
} satisfies Record<string, ImageSourcePropType>;

export type IconName = keyof typeof ICONS;

/** Only a picture. The button around it carries the words for a screen reader. */
export function Icon({ name, size = 24, tint }: { name: IconName; size?: number; tint: string }) {
  return <Image source={ICONS[name]} tintColor={tint} resizeMode="contain" style={{ width: size, height: size }} />;
}
