import React from "react";
import MobileSelect from "@/components/shared/MobileSelect";
import { useT } from "@/lib/i18n";
import { useAuth } from "@/lib/AuthContext";
import { sortCityKeysForDisplay } from "@/lib/cities";
import { getActiveCityKeys, useCitiesVersion } from "@/lib/cityStore";

// The one city picker used everywhere: MobileSelect's bottom sheet, with
// search, over every active city in display order. The list comes from the
// server (lib/cityStore.js, managed on the Cities screen), falling back to
// the bundled CITY_KEYS until it has loaded. leadingOptions go
// first, e.g. an "all cities" filter or a "no city" choice.
export default function CitySelect({ value, onValueChange, placeholder, leadingOptions = [], className }) {
  const t = useT();
  const { user } = useAuth();
  useCitiesVersion();
  const options = [
    ...leadingOptions,
    ...sortCityKeysForDisplay(getActiveCityKeys(), t, user?.preferred_language || "ar").map((key) => ({ value: key, label: t[key] || key })),
  ];
  return <MobileSelect value={value} onValueChange={onValueChange} options={options} placeholder={placeholder} className={className} />;
}
