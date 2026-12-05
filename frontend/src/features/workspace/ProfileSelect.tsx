import type { EvaluationProfile } from "./types";

// Moved unchanged from src/main.tsx.
export function ProfileSelect({ profiles, value, onChange }: { profiles: EvaluationProfile[]; value: string; onChange: (id: string) => void }) {
  const named = profiles.filter((profile) => profile.id !== null);
  return <label>Policy and identity profile<select value={value} onChange={(e) => onChange(e.target.value)}>
    <option value="">Built-in default policy, empty identity map</option>
    {named.map((profile) => <option key={profile.id} value={profile.id ?? ""} disabled={!profile.available}>{profile.label}{profile.available ? ` · ${profile.people ?? 0} people · policy ${(profile.policy_hash ?? "").slice(0, 12)}` : " · unavailable (invalid on the server)"}</option>)}
  </select></label>;
}
