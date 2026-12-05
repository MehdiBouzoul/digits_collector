import type {
  CommunityStatsResponse,
  NextDigitResponse,
  SampleCreatedResponse,
} from "../types";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");

function buildUrl(path: string): string {
  return `${API_BASE_URL}${path}`;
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
