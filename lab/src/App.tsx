import { useEffect, useState } from "react";
import { firstLocale, messages, storeLocale } from "./messages/index.ts";

export function App() {
  const [locale, setLocale] = useState(firstLocale);
  const text = messages[locale];
  const other = locale === "en" ? "tr" : "en";

  useEffect(() => {
    document.documentElement.lang = locale;
    document.title = `${text.name}: ${text.title}`;
  }, [locale, text]);

  const change = () => {
    storeLocale(other);
    setLocale(other);
  };

  return (
    <div className="mx-auto flex min-h-dvh max-w-5xl flex-col px-5 sm:px-10">
      <header className="flex h-18 items-center justify-between">
        <span className="text-2xl font-black">{text.name}</span>
        <button
          type="button"
          lang={other}
          onClick={change}
          className="h-11 rounded-full border-2 border-ink bg-white px-5 font-semibold"
        >
          {text.otherLanguage}
        </button>
      </header>
      <main className="grow py-12">
        <h1 className="max-w-2xl text-4xl font-extrabold text-balance sm:text-6xl">{text.title}</h1>
        <p className="mt-6 max-w-xl text-lg">{text.text}</p>
        <p className="mt-6 font-semibold">{text.progress}</p>
      </main>
      <footer className="flex flex-wrap justify-between gap-x-8 gap-y-2 py-5 font-medium">
        <p>{text.advice}</p>
        <a href="./licenses.txt" className="underline">
          {text.licences}
        </a>
      </footer>
    </div>
  );
}
