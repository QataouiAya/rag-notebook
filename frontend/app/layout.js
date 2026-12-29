import "./globals.css";

export const metadata = { title: "Mes notebooks", description: "Interroger ses documents avec sources" };

export default function Layout({ children }) {
  return (<html lang="fr" suppressHydrationWarning><body suppressHydrationWarning>{children}</body></html>);
}
