import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app/router";
import "./ui/fonts.css";
import "./ui/tokens.css";
import "./ui/base.css";

const root = document.getElementById("root");
if (root) createRoot(root).render(<StrictMode><App /></StrictMode>);
