import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
// fonts are bundled with the app (no third-party font CDN): Inter + Noto Sans Kannada, docs/design-system.md §3
import "@fontsource/inter/400.css";
import "@fontsource/inter/500.css";
import "@fontsource/inter/600.css";
import "@fontsource/inter/700.css";
import "@fontsource/noto-sans-kannada/400.css";
import "@fontsource/noto-sans-kannada/600.css";
import "@fontsource/noto-sans-kannada/700.css";
import App from "./App";
import { I18nProvider } from "./i18n";
import { ToastProvider } from "./components/toast";
import "./styles.css";
import { registerServiceWorker } from "./pwa";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <I18nProvider>
      <ToastProvider>
        <App />
      </ToastProvider>
    </I18nProvider>
  </StrictMode>,
);

registerServiceWorker();
