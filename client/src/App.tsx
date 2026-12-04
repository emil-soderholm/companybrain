import { useState } from "react";
import Layout from "./components/Layout";
import Sidebar, { type NavSection } from "./components/Sidebar";
import Ask from "./pages/Ask";
import Customers from "./pages/Customers";
import Devices from "./pages/Devices";
import SupportGuides from "./pages/SupportGuides";

const PAGES = {
  devices: Devices,
  customers: Customers,
  guides: SupportGuides,
  ask: Ask,
};

export default function App() {
  const [activeSection, setActiveSection] = useState<NavSection>("customers");
  const CurrentPage = PAGES[activeSection];

  return (
    <Layout sidebar={<Sidebar activeSection={activeSection} onSelectSection={setActiveSection} />}>
      <CurrentPage />
    </Layout>
  );
}
