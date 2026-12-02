import http from "node:http";
import cors from "cors";
import express from "express";
import { Server } from "socket.io";
import { mlConfig, serverConfig } from "./config/mlConfig.js";
import mlRoutes from "./routes/mlRoutes.js";
import { registerSocketHandlers } from "./socket/socketHandler.js";

const app = express();
const server = http.createServer(app);

const allowedOrigins = Array.from(
  new Set([serverConfig.corsOrigin, "http://localhost:5173", "http://127.0.0.1:5173"])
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

registerSocketHandlers(io);
app.set("io", io);

if (process.env.NODE_ENV !== "test") {
  server.listen(serverConfig.port, () => {
    console.log(`[backend] Listening on http://127.0.0.1:${serverConfig.port}`);
    console.log(`[backend] ML Engine URL: ${mlConfig.baseUrl}`);
  });
}

export { app, io, server };
