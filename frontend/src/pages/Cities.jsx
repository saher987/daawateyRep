// Cities screen (/cities), admins and managers: add, rename, hide or show a
// city. Changes reach every city picker on the website and in the installed
// phone apps on their next start, without a new app version
// (backend app/routers/cities.py, lib/cityStore.js). A city is hidden rather
// than deleted: users, events and venues that already use it keep its name.
import React, { useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Navigate } from "react-router-dom";
import { MapPin, Plus, Pencil, Eye, EyeOff, Search } from "lucide-react";
import { base44 } from "@/api/base44Client";
import { useAuth } from "@/lib/AuthContext";
import { useT } from "@/lib/i18n";
import { loadCities } from "@/lib/cityStore";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import PageHeader from "@/components/shared/PageHeader";
import LoadingSpinner from "@/components/shared/LoadingSpinner";
import { toast } from "@/components/ui/use-toast";

const EMPTY = { name_ar: "", name_he: "" };

export default function Cities() {
  const { user } = useAuth();
  const t = useT();
  const queryClient = useQueryClient();
  const lang = user?.preferred_language || "ar";
  const isPrivileged = user?.role === "admin" || user?.role === "manager";

  const [form, setForm] = useState(EMPTY);
  const [editing, setEditing] = useState(null); // { key, name_ar, name_he }
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);

  const { data: cities = [], isLoading } = useQuery({
    queryKey: ["cities-admin"],
    queryFn: () => base44.cities.list(),
    enabled: isPrivileged,
  });

  const shown = useMemo(() => {
    const nameOf = (c) => (lang === "he" ? c.name_he : c.name_ar);
    const q = search.trim().toLowerCase();
    return cities
      .filter((c) => !q || c.name_ar.toLowerCase().includes(q) || c.name_he.toLowerCase().includes(q))
      .sort((a, b) => nameOf(a).localeCompare(nameOf(b), lang));
  }, [cities, search, lang]);

  if (user && !isPrivileged) return <Navigate to="/" replace />;

  // After any change: this screen's list, and the pickers everywhere else.
  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["cities-admin"] });
    loadCities({ force: true });
  };

  const fail = (error) => {
    const exists = error?.status === 409;
    toast({ title: exists ? t.citiesExists : t.citiesError, variant: "destructive" });
  };

  const add = async (e) => {
    e.preventDefault();
    if (!form.name_ar.trim() || !form.name_he.trim()) return;
    setBusy(true);
    try {
      await base44.cities.create({ name_ar: form.name_ar.trim(), name_he: form.name_he.trim() });
      setForm(EMPTY);
      toast({ title: t.citiesAdded });
      await refresh();
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!editing.name_ar.trim() || !editing.name_he.trim()) return;
    setBusy(true);
    try {
      await base44.cities.update(editing.key, { name_ar: editing.name_ar.trim(), name_he: editing.name_he.trim() });
      setEditing(null);
      toast({ title: t.citiesSaved });
      await refresh();
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  const toggle = async (city) => {
    setBusy(true);
    try {
      await base44.cities.update(city.key, { is_active: !city.is_active });
      await refresh();
    } catch (error) {
      fail(error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto p-4 md:p-8 space-y-6">
      <PageHeader title={t.citiesTitle} subtitle={t.citiesSubtitle} />

      <Card className="p-4">
        <form onSubmit={add} className="space-y-3">
          <p className="font-semibold">{t.citiesAdd}</p>
          <div className="grid sm:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="city-name-ar">{t.citiesNameAr}</Label>
              <Input id="city-name-ar" dir="rtl" value={form.name_ar} onChange={(e) => setForm((p) => ({ ...p, name_ar: e.target.value }))} className="h-11" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="city-name-he">{t.citiesNameHe}</Label>
              <Input id="city-name-he" dir="rtl" value={form.name_he} onChange={(e) => setForm((p) => ({ ...p, name_he: e.target.value }))} className="h-11" />
            </div>
          </div>
          <Button type="submit" disabled={busy || !form.name_ar.trim() || !form.name_he.trim()} className="gap-2">
            <Plus className="w-4 h-4" />
            {t.citiesAddButton}
          </Button>
        </form>
      </Card>

      <div className="relative">
        <Search className="w-4 h-4 absolute top-1/2 -translate-y-1/2 start-3 text-muted-foreground" />
        <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t.citiesSearch} className="h-11 ps-9" />
      </div>

      {isLoading ? (
        <LoadingSpinner />
      ) : shown.length === 0 ? (
        <p className="text-center text-muted-foreground py-8">{t.citiesEmpty}</p>
      ) : (
        <Card className="divide-y">
          {shown.map((city) =>
            editing?.key === city.key ? (
              <div key={city.key} className="p-3 space-y-2">
                <div className="grid sm:grid-cols-2 gap-2">
                  <Input aria-label={t.citiesNameAr} dir="rtl" value={editing.name_ar} onChange={(e) => setEditing((p) => ({ ...p, name_ar: e.target.value }))} className="h-10" />
                  <Input aria-label={t.citiesNameHe} dir="rtl" value={editing.name_he} onChange={(e) => setEditing((p) => ({ ...p, name_he: e.target.value }))} className="h-10" />
                </div>
                <div className="flex gap-2">
                  <Button size="sm" onClick={save} disabled={busy}>{t.citiesSave}</Button>
                  <Button size="sm" variant="outline" onClick={() => setEditing(null)}>{t.citiesCancel}</Button>
                </div>
              </div>
            ) : (
              <div key={city.key} className={`p-3 flex items-center gap-3 ${city.is_active ? "" : "opacity-60"}`}>
                <MapPin className="w-4 h-4 text-muted-foreground shrink-0" />
                <div className="flex-1 min-w-0">
                  <p className="font-medium truncate">{city.name_ar}</p>
                  <p className="text-sm text-muted-foreground truncate">{city.name_he}</p>
                </div>
                {!city.is_active && (
                  <span className="text-xs px-2 py-0.5 rounded-full bg-muted text-muted-foreground shrink-0">{t.citiesHidden}</span>
                )}
                <Button size="icon" variant="ghost" aria-label={t.citiesEdit} onClick={() => setEditing({ key: city.key, name_ar: city.name_ar, name_he: city.name_he })}>
                  <Pencil className="w-4 h-4" />
                </Button>
                <Button size="icon" variant="ghost" disabled={busy} aria-label={city.is_active ? t.citiesHide : t.citiesShow} title={city.is_active ? t.citiesHide : t.citiesShow} onClick={() => toggle(city)}>
                  {city.is_active ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </Button>
              </div>
            ),
          )}
        </Card>
      )}
      <p className="text-xs text-muted-foreground">{t.citiesHiddenHint}</p>
    </div>
  );
}
