import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/app-shell";

export const metadata: Metadata = {
  title: {
    default: "Traçabilité des mesures industrielles",
    template: "%s · IMT",
  },
  description:
    "Espace de démonstration pour la traçabilité, les preuves et les limites de validation des mesures industrielles.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fr">
      <body>
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
