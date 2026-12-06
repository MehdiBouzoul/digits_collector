const REVIEWER_ID_STORAGE_KEY = "digit_reviewer_id";

let fallbackSessionReviewerId: string | null = null;

function generateAnonymousId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `rev-${Math.random().toString(36).slice(2, 10)}-${Date.now().toString(36)}`;
}

export function getAnonymousReviewerId(): string {
  try {
    const existing = window.localStorage.getItem(REVIEWER_ID_STORAGE_KEY);
    if (existing && existing.trim()) {
      return existing.trim();
    }
    const created = generateAnonymousId();
    window.localStorage.setItem(REVIEWER_ID_STORAGE_KEY, created);
    return created;
  } catch {
    if (!fallbackSessionReviewerId) {
      fallbackSessionReviewerId = generateAnonymousId();
    }
    return fallbackSessionReviewerId;
  }
}
