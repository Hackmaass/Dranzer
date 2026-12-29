import {
  Accessibility, Bus, CloudRainWind, Construction, Droplets, GraduationCap, HandHeart, HeartPulse, Landmark, Lightbulb,
  PawPrint, ShieldCheck, ShoppingBasket, Siren, Sprout, Trash2, Trees, Waves, Zap, type LucideIcon,
} from "lucide-react";

/** The picture of each kind of work. It has no colour of its own: a colour always means the state of a complaint. */
const DEPARTMENTS: Record<string, LucideIcon> = {
  D001: Construction,
  D002: Droplets,
  D003: Trash2,
  D004: HeartPulse,
  D005: Lightbulb,
  D008: Trees,
  D009: HandHeart,
  D010: Accessibility,
  D011: GraduationCap,
  D012: Bus,
  D013: Sprout,
  D014: PawPrint,
  D015: ShoppingBasket,
  D016: Siren,
  D017: ShieldCheck,
  D018: ShieldCheck,
  D019: CloudRainWind,
};

/** Two problems look different from the rest of their department. */
const CATEGORIES: Record<string, LucideIcon> = {
  C008: Waves,
  C010: Zap,
};

export const kindOf = (departmentId?: string, categoryId?: string): LucideIcon =>
  CATEGORIES[categoryId ?? ""] ?? DEPARTMENTS[departmentId ?? ""] ?? Landmark;
