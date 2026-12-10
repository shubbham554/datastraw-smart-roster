import type { Metadata } from "next";
import "./style.css";

export const metadata: Metadata = {
  title: "Datastraw | Smart Roster",
  description: "Plan and validate monthly workforce coverage.",
};

export default function Layout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}
