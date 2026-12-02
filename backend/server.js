import http from "node:http";
import cors from "cors";
import express from "express";
import { Server } from "socket.io";
import { mlConfig, serverConfig } from "./config/mlConfig.js";
import liveRoutes from "./routes/liveRoutes.js";
import mlRoutes from "./routes/mlRoutes.js";
import { LiveOrchestrator } from "./services/liveOrchestrator.js";
import { LivePoller } from "./services/livePoller.js";
import { registerSocketHandlers } from "./socket/socketHandler.js";

const app = express();
const server = http.createServer(app);

const envOrigins = String(serverConfig.corsOrigin || "")
  .split(",")
  .map((o) => o.trim())
  .filter(Boolean);
const allowedOrigins = Array.from(
  new Set([
    ...envOrigins,
    ...(process.env.NODE_ENV === "production" ? [] : ["http://localhost:5173", "http://127.0.0.1:5173"]),
  ])
);

const io = new Server(server, {
  cors: {
    origin: allowedOrigins,
    methods: ["GET", "POST"],
  },
});

app.use(cors({ origin: allowedOrigins }));
app.use(express.json({ limit: "2mb" }));

app.get("/health", (_req, res) => {
  res.json({
    status: "healthy",
    service: "disaster-backend",
    version: "0.1.0",
    ml_engine_url: mlConfig.baseUrl,
  });
});

app.use("/api/ml", mlRoutes);
app.use("/api", liveRoutes);

const liveOrchestrator = new LiveOrchestrator(io);
const livePoller = new LivePoller(io, liveOrchestrator);
registerSocketHandlers(io);
app.set("io", io);
app.set("liveOrchestrator", liveOrchestrator);
app.set("livePoller", livePoller);

if (process.env.NODE_ENV !== "test") {
  server.listen(serverConfig.port, () => {
    console.log(`[backend] Listening on http://127.0.0.1:${serverConfig.port}`);
    console.log(`[backend] ML Engine URL: ${mlConfig.baseUrl}`);
    console.log(`[backend] Operating Mode: ${serverConfig.operatingMode}`);
    void livePoller.start();
  });
}

export { app, io, server };
