import type { CategoryItem } from "./api/client";
import type { IconName } from "./components/Icon";
import { categoryName, type AppLanguage } from "./i18n/translations";

/** The official types of complaint, C001 to C060, with the picture of their work. The same as in admin-web/src/lib/kinds.ts. */
const KINDS: Record<string, IconName> = {
  C001: "road",
  C002: "road",
  C003: "water",
  C004: "water",
  C005: "water",
  C006: "garbage",
  C007: "garbage",
  C008: "drain",
  C009: "light",
  C010: "power",
  C011: "health",
  C012: "health",
  C016: "park",
  C017: "safe",
  C018: "safe",
  C019: "welfare",
  C020: "school",
  C021: "bus",
  C022: "farm",
  C023: "farm",
  C024: "animal",
  C025: "food",
  C026: "siren",
  C027: "storm",
  C030: "health",
  C031: "road",
  C032: "water",
  C033: "drain",
  C034: "park",
  C036: "health",
  C038: "road",
  C039: "farm",
  C040: "school",
  C041: "road",
  C042: "water",
  C043: "drain",
  C044: "park",
  C046: "health",
  C048: "road",
  C049: "food",
  C050: "bus",
  C051: "road",
  C052: "water",
  C053: "drain",
  C054: "park",
  C056: "health",
  C058: "road",
  C059: "welfare",
  C060: "safe",
};

export const kindOf = (categoryId: string): IconName => KINDS[categoryId] ?? "office";

/** The chat sends the type only by its name, in the language that was spoken then. */
const named = (name: string, categories: CategoryItem[]) =>
  categories.find((c) => c.subcategory === name || (["mr", "hi", "en"] as const).some((language) => categoryName(c.category_id, language, c.subcategory) === name));
export const kindNamed = (name: string, categories: CategoryItem[]): IconName => kindOf(named(name, categories)?.category_id ?? "");
/** The same type in the language that is chosen now. */
export const nameNow = (name: string, language: AppLanguage, categories: CategoryItem[]): string => {
  const kind = named(name, categories);
  return kind ? categoryName(kind.category_id, language, kind.subcategory) : name;
};
