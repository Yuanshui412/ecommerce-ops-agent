/**
 * Pi extension: only the four business tools. Call Python via localhost HTTP.
 * On session_start, dump active tool names to ECOM_OPS_TOOL_SNAPSHOT_PATH for
 * non-LLM whitelist verification.
 *
 * turn_id: ONLY the server-injected ECOM_OPS_TURN_ID is used. If the model
 * passes a different turn_id, the call is rejected (cannot switch seller/role).
 */
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";
import { writeFileSync } from "node:fs";

const BASE = process.env.ECOM_OPS_TOOLS_BASE || "http://127.0.0.1:8000";

async function callTool(path: string, turnId: string, params: Record<string, unknown>) {
  const res = await fetch(BASE + path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ turn_id: turnId, params }),
  });
  const text = await res.text();
  let body: unknown = text;
  try {
    body = JSON.parse(text);
  } catch {
    /* keep text */
  }
  if (!res.ok) {
    return {
      content: [{ type: "text" as const, text: "tool error " + res.status + ": " + text }],
      details: { ok: false, status: res.status, body },
    };
  }
  return {
    content: [{ type: "text" as const, text: typeof body === "string" ? body : JSON.stringify(body) }],
    details: { ok: true, body },
  };
}

/** Exported for non-LLM unit tests (Node). */
export function resolveBoundTurnId(
  envTurnId: string | undefined,
  paramTurnId: string | undefined,
): string {
  const bound = (envTurnId || "").trim();
  if (!bound) {
    throw new Error("ECOM_OPS_TURN_ID missing; server must bind the turn before Pi starts");
  }
  if (paramTurnId != null && String(paramTurnId).trim() !== "" && String(paramTurnId) !== bound) {
    throw new Error(
      "turn_id mismatch: refusing model-supplied turn_id that differs from ECOM_OPS_TURN_ID",
    );
  }
  return bound;
}

function turnIdFrom(params: { turn_id?: string }) {
  return resolveBoundTurnId(process.env.ECOM_OPS_TURN_ID, params.turn_id);
}

function writeToolSnapshot(pi: ExtensionAPI) {
  const path = process.env.ECOM_OPS_TOOL_SNAPSHOT_PATH;
  if (!path) return;
  const active = pi.getActiveTools();
  const all = pi.getAllTools().map((t: { name: string }) => t.name);
  writeFileSync(
    path,
    JSON.stringify({ active, all, all_names: all, at: new Date().toISOString() }, null, 2),
    "utf8",
  );
}

export default function (pi: ExtensionAPI) {
  pi.on("session_start", async () => {
    setTimeout(() => {
      try {
        writeToolSnapshot(pi);
      } catch (err) {
        console.error("ECOM_OPS tool snapshot failed", err);
      }
    }, 0);
  });

  pi.registerCommand("ecom_ops_dump_tools", {
    description: "Dump active Pi tools to snapshot file (no model)",
    handler: async (_args, _ctx) => {
      writeToolSnapshot(pi);
    },
  });

  pi.registerTool({
    name: "lookup_metric_catalog",
    label: "查指标口径",
    description: "只读查询现有 YAML 口径目录中的指标定义。不要填写 role 或 seller_id。不要填写 turn_id。",
    parameters: Type.Object({
      turn_id: Type.Optional(Type.String({ description: "忽略；仅服务端 ECOM_OPS_TURN_ID 生效" })),
      metric_id: Type.Optional(Type.String()),
    }),
    async execute(_id, params) {
      const turnId = turnIdFrom(params);
      const { turn_id: _t, ...rest } = params as Record<string, unknown>;
      return callTool("/internal/agent-tools/metric-catalog", turnId, rest);
    },
  });

  pi.registerTool({
    name: "query_metrics",
    label: "问数",
    description: "进入现有问数支路，只读取数。不要填写 role、seller_id 或 turn_id。",
    parameters: Type.Object({
      turn_id: Type.Optional(Type.String()),
      focus: Type.Optional(Type.String()),
    }),
    async execute(_id, params) {
      const turnId = turnIdFrom(params);
      const { turn_id: _t, ...rest } = params as Record<string, unknown>;
      return callTool("/internal/agent-tools/query", turnId, rest);
    },
  });

  pi.registerTool({
    name: "analyze_ops",
    label: "经营分析",
    description: "进入现有分析支路，可附带待审批执行单，不直接写库。不要填写 role、seller_id 或 turn_id。",
    parameters: Type.Object({
      turn_id: Type.Optional(Type.String()),
      focus: Type.Optional(Type.String()),
    }),
    async execute(_id, params) {
      const turnId = turnIdFrom(params);
      const { turn_id: _t, ...rest } = params as Record<string, unknown>;
      return callTool("/internal/agent-tools/analyze", turnId, rest);
    },
  });

  pi.registerTool({
    name: "generate_ops_report",
    label: "生成经营报告",
    description: "生成对话内带图经营报告。模型可填入参只有用户问题和周期。不要填写 role、seller_id 或 turn_id。",
    parameters: Type.Object({
      turn_id: Type.Optional(Type.String()),
      question: Type.Optional(Type.String({ description: "用户问题" })),
      period: Type.Optional(Type.String({ description: "报告周期，如 2018-07 或 2018年7月" })),
    }),
    async execute(_id, params) {
      const turnId = turnIdFrom(params);
      const { turn_id: _t, ...rest } = params as Record<string, unknown>;
      return callTool("/internal/agent-tools/report", turnId, rest);
    },
  });

  try {
    writeToolSnapshot(pi);
  } catch (err) {
    console.error("ECOM_OPS factory tool snapshot failed", err);
  }
}
