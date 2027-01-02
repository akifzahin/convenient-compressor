import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import "@fontsource-variable/bricolage-grotesque"
import "./index.css"
import "./theme.css"
import App from "./App"
import { enableZoomKeys } from "@/app/zoom"

enableZoomKeys()

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
