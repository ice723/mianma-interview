export function statusLabel(status: string | null | undefined) {
  const map: Record<string, string> = {
    READY: "对照完成",
    PARSING: "正在解析",
    FAILED: "失败",
    PENDING: "等待解析",
    STARTING: "正在开始",
    WAITING_ANSWER: "等待回答",
    SCORING: "正在评分",
    FINISHED: "已完成",
    RUNNING: "进行中",
    PAUSED: "已暂停",
  };
  if (!status) return "";
  return map[status] || status;
}

export function modeLabel(mode: string | null | undefined) {
  if (!mode) return "尚未完成";
  if (mode === "openai") return "智能分析";
  if (!mode || mode === "mock") return "";
  return "";
}

export function evidenceLine(item: any) {
  if (!item) return "";
  const owner = item.owner || "";
  const symbol = item.symbol || "";
  const name = owner && symbol && owner !== symbol ? `${owner}.${symbol}` : (symbol || owner || "未命名符号");
  const file = item.file || item.file_path || "";
  const start = item.start ?? item.start_line ?? "";
  const end = item.end ?? item.end_line ?? start;
  return `${name}，${file}，第 ${start} 行到第 ${end} 行`;
}

export function parseEvidence(raw: any): { items: any[]; compare: any[] } {
  let value = raw;
  if (typeof raw === "string") {
    try { value = JSON.parse(raw); } catch { return { items: [], compare: [] }; }
  }
  if (Array.isArray(value)) return { items: value, compare: [] };
  if (value && typeof value === "object") {
    return {
      items: Array.isArray(value.items) ? value.items : [],
      compare: Array.isArray(value.compare) ? value.compare : [],
    };
  }
  return { items: [], compare: [] };
}

export function typeLabel(value: string | null | undefined) {
  return ({
    COMPREHENSIVE: "综合",
    TECH: "技术",
    PROJECT: "项目深挖",
    HR: "HR",
  } as any)[value || ""] || value || "综合";
}

export function difficultyLabel(value: string | null | undefined) {
  return ({ INTERN: "实习", CAMPUS: "校招" } as any)[value || ""] || value || "实习";
}

export function asList(value: any): any[] {
  if (value == null || value === "") return [];
  if (Array.isArray(value)) return value;
  if (typeof value === "string") {
    try {
      const parsed = JSON.parse(value);
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return value.trim() ? [value] : [];
    }
  }
  return [];
}
