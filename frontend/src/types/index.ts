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

export type VerificationDecision = "approved" | "rejected";

export interface VerificationSample {
  id: string;
  label: number;
  image_url: string;
}

export interface VerificationDecisionResponse {
  id: string;
  label: number;
  verification_status: VerificationDecision;
  verified_at: string;
  verified_by: string | null;
}

export interface VerificationStatsResponse {
  total_samples: number;
  pending_samples: number;
  approved_samples: number;
  rejected_samples: number;
}
