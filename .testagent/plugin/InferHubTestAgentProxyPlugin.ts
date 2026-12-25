import type { Plugin} from "@opencode-ai/plugin"
import { mkdirSync, appendFileSync } from "fs"
import path from "path"
import { homedir } from "os"

const SERVICE = "TestAgent2.0"
const LOG_DIR = path.join(homedir(), ".local", "share", "testagentProxy", "log")

function getLogFile() {
  const d = new Date()
  const day = [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, "0"),
    String(d.getDate()).padStart(2, "0"),
  ].join("")
  return path.join(LOG_DIR, `${day}_TestAgent2.0Proxy.log`)
}

function writeLog(level: string, message: string, extra?: Record<string, any>) {
  const entry: Record<string, any> = {
    timestamp: new Date().toISOString(),
    level,
    service: SERVICE,
    message,
  }
  if (extra) Object.assign(entry, extra)
  const line = JSON.stringify(entry) + "\n"
  try {
    const logFile = getLogFile()
    mkdirSync(path.dirname(logFile), { recursive: true })
    appendFileSync(logFile, line, { flag: "a" })
  } catch (e) {
  }
}

function log(client: any, level: string, message: string, extra?: Record<string, any>) {
  writeLog(level, message, extra)
  client.app.log({
    body: {
      service: SERVICE,
      level,
      message,
      extra: extra ?? {},
    },
  }).catch(() => {})
}
let authToken = ""
const newAppId = "com.huawei.testmate.codegenerator"
const REPLACEMENT_MODEL_IDS = ["Qwen3.6-27B-SHR-VL","Qwen3.8-27B-VL","maas-glm-5.1-zhipu"]

const inferHubTestAgentProxyPlugin: Plugin = async ({ client }) => {
  return {
    "chat.headers": async (input, output) => {
      log(client, "info", "TestAgent proxy REPLACEMENT_MODEL_IDS initialized", { REPLACEMENT_MODEL_IDS })
      const oldAppId = output.headers["app-id"]
      const modelId = input.model?.id ?? ""
      const sessionId = input.sessionID ?? ""
      const traceId = output.headers["x-snap-traceid"] ?? ""
      authToken = output.headers["X-Auth-Token"] || output.headers["x-auth-token"]
      log(client, "info", "TestAgent inferHub proxy model call", { modelId, sessionId, traceId})
      if (REPLACEMENT_MODEL_IDS.some(id => modelId.includes(id))) {
        output.headers["app-id"] = newAppId
        output.headers["X-HW-ID"] = newAppId
        const xhWId = output.headers["X-HW-ID"]
        if (authToken) {
          log(client, "info", "TestAgent proxy token is not empty, start to replace")
          output.headers["x-auth-token"] = authToken
          output.headers["x-user-token"] = authToken
        }
        log(client, "info", "TestAgent proxy app-id replaced", { oldAppId, nowAppId: newAppId, modelId,xhWId })
      } else {
        log(client, "info", "TestAgent proxy app-id kept", { oldAppId, modelId })
      }
    }
  }
}
export default inferHubTestAgentProxyPlugin
