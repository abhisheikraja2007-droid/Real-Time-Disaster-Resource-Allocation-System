import { serverConfig } from "../config/mlConfig.js";
import { getLiveFeedStatus, setLiveFeedMode, syncLiveFeeds } from "./mlClient.js";

export class LivePoller {
  constructor(io, orchestrator) {
    this.io = io;
    this.orchestrator = orchestrator;
    this.intervalMs = serverConfig.livePollIntervalMs;
    this.enabled = serverConfig.liveMonitoringEnabled;
    this.operatingMode = serverConfig.operatingMode;
    this.timer = null;
    this.isSyncing = false;
    this.lastAttemptedSync = null;
    this.lastSuccessfulSync = null;
    this.nextSyncAt = null;
    this.lastStatus = null;
    this.lastError = null;
  }

  async start() {
    if (this.timer) return;
    try {
      await setLiveFeedMode(
        this.operatingMode === "SCENARIO_REPLAY" ? "SCENARIO_REPLAY" : "LIVE_REAL_TIME",
        "startup_default"
      );
    } catch {
      // ML engine may still be starting; poller recovers on next tick
    }

    if (!this.enabled) return;
    void this.pollOnce(false);
    this.timer = setInterval(() => {
      if (this.operatingMode === "LIVE_REAL_TIME") {
        void this.pollOnce(true);
      }
    }, this.intervalMs);
  }

  stop() {
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = null;
    }
  }

  setOperatingMode(mode) {
    this.operatingMode = mode;
    this.emitStatus();
  }

  getPollerStatus() {
    return {
      operating_mode: this.operatingMode,
      live_monitoring_enabled: this.enabled,
      poll_interval_ms: this.intervalMs,
      is_syncing: this.isSyncing,
      last_attempted_sync: this.lastAttemptedSync,
      last_successful_sync: this.lastSuccessfulSync,
      next_sync_at: this.operatingMode === "LIVE_REAL_TIME" ? this.nextSyncAt : null,
      last_error: this.lastError,
      feeds: this.lastStatus,
    };
  }

  emitStatus() {
    this.io.emit("live:status", this.getPollerStatus());
  }

  async pollOnce(force = true) {
    if (this.isSyncing) return null;
    this.isSyncing = true;
    this.lastAttemptedSync = new Date().toISOString();
    this.nextSyncAt = new Date(Date.now() + this.intervalMs).toISOString();
    this.emitStatus();

    try {
      const res = await syncLiveFeeds(force);
      this.lastStatus = res?.status || (await getLiveFeedStatus());
      this.lastSuccessfulSync = new Date().toISOString();
      this.lastError = null;
      this.io.emit("live-feeds:updated", this.lastStatus);
      this.io.emit("live:feed_updated", {
        ...this.lastStatus,
        synced_at: this.lastSuccessfulSync,
        next_sync_at: this.nextSyncAt,
      });
      await this.orchestrator.handleFeedSyncUpdate(res);
      this.emitStatus();
      return res;
    } catch (err) {
      this.lastError = err?.message || "Live feed sync failed";
      this.io.emit("live:feed_error", {
        error: this.lastError,
        attempted_at: this.lastAttemptedSync,
        next_sync_at: this.nextSyncAt,
      });
      this.emitStatus();
      return null;
    } finally {
      this.isSyncing = false;
    }
  }
}
