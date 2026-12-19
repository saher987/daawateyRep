// Public FAQ page (/faq), Arabic and Hebrew. Written for visitors and for
// search engines / ChatGPT, which often quote answers from pages laid out as
// questions. index.html carries the same Q&A as FAQPage structured data and
// in its no-JavaScript block, so keep the three in step when editing.
// Every answer describes a feature the app has today (Home.jsx's steps).
import React from "react";
import { Link } from "react-router-dom";
import { MessageCircle } from "lucide-react";
import { translations, usePublicLanguage } from "@/lib/i18n";
import AuthLanguageToggle from "@/components/AuthLanguageToggle";
import BrandLogo from "@/components/shared/BrandLogo";

// Same WhatsApp line as the home page's "start your event" button.
const WHATSAPP_NUMBER = "972545641116";
const QUESTIONS = [1, 2, 3, 4, 5, 6, 7, 8, 9];

export default function Faq() {
  const [lang, setLang] = usePublicLanguage();
  const t = translations[lang] || translations.ar;
  const whatsappUrl = `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(t.homeWhatsappText)}`;

  return (
    <div className="min-h-screen bg-background py-10 px-4" dir="rtl">
      <div className="max-w-3xl mx-auto">
        <AuthLanguageToggle lang={lang} onChange={setLang} />
        <header className="text-center space-y-2 mb-8">
          <Link to="/" aria-label={t.faqBackHome} className="inline-block">
            <span className="flex justify-center"><BrandLogo className="h-16" /></span>
          </Link>
          <h1 className="text-3xl font-display font-bold">{t.faqTitle}</h1>
          <p className="text-muted-foreground">{t.faqSubtitle}</p>
        </header>

        <div className="rounded-2xl border bg-card divide-y">
          {QUESTIONS.map((n) => (
            <details key={n} className="group p-5" open={n === 1}>
              <summary className="cursor-pointer font-semibold text-base list-none flex justify-between gap-3">
                <h2 className="text-base font-semibold">{t[`faqQ${n}`]}</h2>
                <span aria-hidden="true" className="text-muted-foreground group-open:rotate-45 transition-transform">+</span>
              </summary>
              <p className="mt-3 text-muted-foreground leading-relaxed">{t[`faqA${n}`]}</p>
            </details>
          ))}
        </div>

        <div className="mt-8 rounded-2xl bg-[#171C26] text-white p-6 text-center space-y-3">
          <p className="text-lg font-bold">{t.faqMoreTitle}</p>
          <p className="text-[#AEB3BD]">{t.faqMoreText}</p>
          <a
            href={whatsappUrl}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-2 h-12 px-6 rounded-full bg-[#E2C68F] text-[#171C26] font-extrabold"
          >
            <MessageCircle className="w-5 h-5" aria-hidden="true" />
            {t.homeStart}
          </a>
        </div>

        <p className="text-center mt-6 text-sm">
          <Link to="/" className="text-muted-foreground hover:underline">{t.faqBackHome}</Link>
        </p>
      </div>
    </div>
  );
}
