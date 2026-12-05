// Moved unchanged from src/main.tsx.

export function findingLabel(change: string): string {
  return change.replaceAll("_", " ");
}

export function evaluationRequest(pullRequestNumber: number, profileId: string): { pull_request_number: number; profile_id?: string } {
  return profileId ? { pull_request_number: pullRequestNumber, profile_id: profileId } : { pull_request_number: pullRequestNumber };
}
