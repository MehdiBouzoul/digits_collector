export interface NextDigitResponse {
  digit: number;
}

export interface SampleCreatedResponse {
  id: string;
  label: number;
  status: string;
  next_digit?: number;
}

export interface CommunityStatsResponse {
  total_samples: number;
  today_samples: number;
}
