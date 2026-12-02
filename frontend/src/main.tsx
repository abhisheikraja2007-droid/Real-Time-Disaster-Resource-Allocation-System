import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { ResponderPage } from "./pages/ResponderPage";
import { SOSPage } from "./pages/SOSPage";
import "./index.css";

const pathname = window.location.pathname;
const RootView =
  pathname === "/sos" ? SOSPage : pathname === "/responder" ? ResponderPage : App;

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <RootView />
  </StrictMode>
);
