import type {
  CommunityStatsResponse,
  NextDigitResponse,
  SampleCreatedResponse,
  VerificationDecision,
  VerificationDecisionResponse,
  VerificationSample,
  VerificationStatsResponse,
} from "../types";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

function buildUrl(path: string): string {
  return `${API_BASE_URL}${path}`;
}

export function resolveApiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) {
    return path;
  }
  return buildUrl(path.startsWith("/") ? path : `/${path}`);
}

export class AlreadyReviewedError extends Error {
  constructor(message = "Sample was already reviewed.") {
    super(message);
    this.name = "AlreadyReviewedError";
  }
}

export async function fetchNextDigit(signal?: AbortSignal): Promise<NextDigitResponse> {
  const response = await fetch(buildUrl("/api/digits/next"), {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    signal,
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch next digit (${response.status})`);
  }

  const data = (await response.json()) as Partial<NextDigitResponse>;
  if (typeof data.digit !== "number" || !Number.isInteger(data.digit) || data.digit < 0 || data.digit > 9) {
    throw new Error("Invalid next digit payload");
  }

  return { digit: data.digit };
}

export async function submitSample(label: number, imageBlob: Blob): Promise<SampleCreatedResponse> {
  const formData = new FormData();
  formData.append("label", String(label));
  formData.append("image", imageBlob, "digit.png");

  const response = await fetch(buildUrl("/api/samples"), {
    method: "POST",
    body: formData,
  });

  if (!response.ok) {
    throw new Error(`Failed to submit sample (${response.status})`);
  }

  return (await response.json()) as SampleCreatedResponse;
}

export async function fetchCommunityStats(signal?: AbortSignal): Promise<CommunityStatsResponse> {
  const response = await fetch(buildUrl("/api/stats"), {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    signal,
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch community stats (${response.status})`);
  }

  const data = (await response.json()) as Partial<CommunityStatsResponse>;
  if (typeof data.total_samples !== "number" || typeof data.today_samples !== "number") {
    throw new Error("Invalid community stats payload");
  }

  return {
    total_samples: data.total_samples,
    today_samples: data.today_samples,
  };
}

export async function fetchNextVerificationSample(
  signal?: AbortSignal
): Promise<VerificationSample | null> {
  const response = await fetch(buildUrl("/api/verification/next"), {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    signal,
  });

  if (response.status === 204 || response.status === 404) {
    return null;
  }

  if (!response.ok) {
    throw new Error(`Failed to fetch next sample (${response.status})`);
  }

  const data = (await response.json()) as Partial<VerificationSample> | null;
  if (data === null) {
    return null;
  }

  if (
    typeof data.id !== "string" ||
    typeof data.label !== "number" ||
    !Number.isInteger(data.label) ||
    data.label < 0 ||
    data.label > 9 ||
    typeof data.image_url !== "string"
  ) {
    throw new Error("Invalid verification sample payload");
  }

  return {
    id: data.id,
    label: data.label,
    image_url: data.image_url,
  };
}

export async function submitVerificationDecision(
  sampleId: string,
  decision: VerificationDecision,
  reviewerId?: string
): Promise<VerificationDecisionResponse> {
  const response = await fetch(buildUrl(`/api/verification/${sampleId}/decision`), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: JSON.stringify({
      decision,
      ...(reviewerId ? { reviewer_id: reviewerId } : {}),
    }),
  });

  if (response.status === 409) {
    throw new AlreadyReviewedError();
  }

  if (!response.ok) {
    throw new Error(`Failed to save verification decision (${response.status})`);
  }

  return (await response.json()) as VerificationDecisionResponse;
}

export async function fetchVerificationStats(
  signal?: AbortSignal
): Promise<VerificationStatsResponse> {
  const response = await fetch(buildUrl("/api/verification/stats"), {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    signal,
  });

  if (!response.ok) {
    throw new Error(`Failed to fetch verification stats (${response.status})`);
  }

  const data = (await response.json()) as Partial<VerificationStatsResponse>;
  if (
    typeof data.total_samples !== "number" ||
    typeof data.pending_samples !== "number" ||
    typeof data.approved_samples !== "number" ||
    typeof data.rejected_samples !== "number"
  ) {
    throw new Error("Invalid verification stats payload");
  }

  return {
    total_samples: data.total_samples,
    pending_samples: data.pending_samples,
    approved_samples: data.approved_samples,
    rejected_samples: data.rejected_samples,
  };
}
