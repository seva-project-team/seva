import * as RT from "@radix-ui/react-toast";
import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import { useT } from "../i18n";

type Item = { id: number; text: string };
const Ctx = createContext<(text: string) => void>(() => {});

/** Show a short message, e.g. after every simulated side effect (design system §5: Toast). */
export const useToast = () => useContext(Ctx);

export function ToastProvider({ children }: { children: ReactNode }) {
  const { t } = useT();
  const [items, setItems] = useState<Item[]>([]);
  const show = useCallback((text: string) => setItems((xs) => [...xs, { id: Date.now() + Math.random(), text }]), []);
  const drop = (id: number) => setItems((xs) => xs.filter((x) => x.id !== id));
  return (
    <Ctx.Provider value={show}>
      <RT.Provider duration={6000} label={t("Notification")}>
        {children}
        {items.map((it) => (
          <RT.Root key={it.id} className="toast" type="foreground" onOpenChange={(open) => !open && drop(it.id)}>
            <RT.Description className="grow">{it.text}</RT.Description>
            <RT.Close asChild><button className="sm">{t("OK")}</button></RT.Close>
          </RT.Root>
        ))}
        <RT.Viewport className="toast-viewport" />
      </RT.Provider>
    </Ctx.Provider>
  );
}
