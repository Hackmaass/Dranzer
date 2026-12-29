import type { CategoryItem } from "./api/client";
import type { IconName } from "./components/Icon";
import { categoryName, type AppLanguage } from "./i18n/translations";

/** The official types of complaint, C001 to C030, with the picture of their work. The same as in admin-web/src/lib/kinds.ts. */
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
};

export const kindOf = (categoryId: string): IconName => KINDS[categoryId] ?? "office";

/** The chat sends the type only by its name. */
export const kindNamed = (name: string, language: AppLanguage, categories: CategoryItem[]): IconName =>
  kindOf(categories.find((c) => categoryName(c.category_id, language, c.subcategory) === name)?.category_id ?? "");
