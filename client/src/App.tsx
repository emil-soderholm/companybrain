// Hallitsee sovelluksen näkymiä ja tietueiden välistä navigointia.
import { useState } from "react";
import Layout from "./components/Layout";
import Sidebar, { type NavSection } from "./components/Sidebar";
import Ask, { type AskResult } from "./pages/Ask";
import Customers from "./pages/Customers";
import Devices from "./pages/Devices";
import SupportGuides from "./pages/SupportGuides";

type View = { section: NavSection; recordId?: string };

export default function App() {
  const [view, setView] = useState<View>({ section: "devices" });
  // Säilyttää viimeisimmän Ask-vastauksen myös näkymää vaihdettaessa.
  const [askResult, setAskResult] = useState<AskResult | null>(null);

  return (
    <Layout sidebar={<Sidebar activeSection={view.section} onSelectSection={(section) => setView({ section })} />}>
      {view.section === "customers" && (
        <Customers
          initialCustomerId={view.recordId}
          onViewDevice={(recordId) => setView({ section: "devices", recordId })}
        />
      )}
      {view.section === "devices" && (
        <Devices initialDeviceId={view.recordId} onViewCustomer={(recordId) => setView({ section: "customers", recordId })} />
      )}
      {view.section === "guides" && <SupportGuides />}
      {view.section === "ask" && <Ask result={askResult} onResult={setAskResult} />}
    </Layout>
  );
}
