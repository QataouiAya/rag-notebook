import "./globals.css";

export const metadata = { title: "Mes notebooks", description: "Interroger ses documents avec sources" };

export default function Layout({ children }) {
  return (<html lang="fr"><body>{children}</body></html>);
}
