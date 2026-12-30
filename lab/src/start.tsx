import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App.tsx";
import { type Connect, Lab } from "./lab/lab.ts";
import "./style.css";

/** Show the page. The words in the charts are measured, so the font has to be there first. */
export function start(connect: Connect): void {
  const element = document.getElementById("root");
  if (element === null) throw new Error("The page has no #root element");
  const root = createRoot(element);
  const lab = new Lab(connect);
  const show = () => {
    root.render(
      <StrictMode>
        <App lab={lab} />
      </StrictMode>,
    );
  };
  document.fonts.load("700 16px Gabarito", "a\u0131\u011f").then(show, show);
}
