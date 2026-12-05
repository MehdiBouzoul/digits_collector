import type { NextDigitResponse, SampleCreatedResponse } from "../types";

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

  return (await response.json()) as NextDigitResponse;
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
