// The live city list, from the server (backend app/routers/cities.py), so a
// city an admin adds on the Cities screen reaches every picker on the website
// and in the installed phone apps without a new app version.
//
// How it fits the existing code: city keys have always been looked up as
// t[key] (CitySelect, Venues, PlannedWeddings, exports, ...). Rather than
// change every one of those, the server's names are written into
// translations.ar / translations.he under each key (i18n.jsx hands its
// translations over through attachTranslations, which also avoids an
// import cycle), and I18nProvider re-renders when they change. Until the first load succeeds (offline, or
// the very first launch), the list bundled in cities.js and its i18n.jsx
// names are used, so a picker is never empty. The last list loaded is kept
// in localStorage, so the next launch starts from it.
import { useSyncExternalStore } from "react";
import { CITY_KEYS } from "@/lib/cities";
import { base44 } from "@/api/base44Client";

const STORAGE_KEY = "cities_cache_v1";

let cities = readCache(); // [{ key, name_ar, name_he, is_active }] or null
let translations = null; // i18n.jsx's { ar, he }, set by attachTranslations
let version = 0;
const listeners = new Set();
let loading = null;

function readCache() {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
    return Array.isArray(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function applyNames(list) {
  if (!translations) return;
  for (const city of list || []) {
    if (city.name_ar) translations.ar[city.key] = city.name_ar;
    if (city.name_he) translations.he[city.key] = city.name_he;
  }
}

// Called once by i18n.jsx at load, with its own translations object.
export function attachTranslations(target) {
  translations = target;
  applyNames(cities);
}

function setCities(list) {
  cities = list;
  applyNames(list);
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
  } catch {
    // Storage full or blocked: the list still works for this session.
  }
  version += 1;
  listeners.forEach((listener) => listener());
}

// Once per app start (I18nProvider); force after an edit on the Cities screen.
export function loadCities({ force = false } = {}) {
  if (loading && !force) return loading;
  loading = base44.cities
    .list()
    .then((list) => {
      if (Array.isArray(list) && list.length) setCities(list);
      return list;
    })
    .catch(() => null);
  return loading;
}

// Keys a picker offers: the active cities, "other" always last. Display
// order is decided by sortCityKeysForDisplay.
export function getActiveCityKeys() {
  if (!cities) return CITY_KEYS;
  return [...cities.filter((c) => c.is_active).map((c) => c.key), "other"];
}

// Every known city, hidden ones too (Import invitees matches typed names).
export function getAllCityKeys() {
  if (!cities) return CITY_KEYS;
  return [...cities.map((c) => c.key), "other"];
}

export function getCities() {
  return cities;
}

function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

// Changes whenever a new list arrives; components that read city names
// through t[key] re-render on it (I18nProvider).
export function useCitiesVersion() {
  return useSyncExternalStore(subscribe, () => version);
}
