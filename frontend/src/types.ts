export type Evidence = { page: number; quote: string };
export type User = { email: string; name: string; role: 'viewer' | 'reviewer' | 'admin' };
export type OutcomeCode = 'return' | 'clarify' | 'ready';
export type Outcome = { code: OutcomeCode; label: string; reasons: string[]; more: number };
export type Level = 'low' | 'medium' | 'high';

export type DocRow = {
  id: string; filename: string; ext: string; size: number; status: 'queued' | 'processing' | 'done' | 'failed';
  stage: string | null; error: string | null; uploaded_by: string; created_at: string; seconds: number | null;
  title?: string; state?: string | null; sector?: string | null; cost?: string; completeness?: number; contradictions?: number;
  risk?: { score: number; level: Level }; outcome?: Outcome; pages?: number;
  decision?: { decision: DecisionCode; decided_by: string; created_at: string } | null;
};
export type DecisionCode = 'forward' | 'clarify' | 'return';

export type Check = { id: string; title: string; status: 'pass' | 'fail' | 'not_checked'; detail: string; severity: string | null; evidence: Evidence[] };
export type Item = { id: string; title: string; clause: string; weight: number; group: 'guideline' | 'practice'; ask: string; status: 'met' | 'partial' | 'missing'; note: string | null; evidence: Evidence | null };
export type Factor = { title: string; points: number; fix: string; evidence: Evidence | null; lever: string | null };
export type Risk = { score: number; level: Level; categories: { id: string; score: number; level: Level; factors: Factor[] }[]; levers: { id: string; label: string; help: string }[] };
export type Scheme = { id: string; name: string; ministry: string; funding: string; period: string; summary: string; caveat: string; sources: string[]; fit: 'yes' | 'possible' | 'no'; tests: { name: string; result: 'yes' | 'no' | 'unknown'; detail: string }[] };
export type Park = { name: string; state: string; lat: number; lon: number; radius_km: number; edge_km: number };
type Fact<T> = (T & { evidence: Evidence }) | null;

export type Result = {
  facts: {
    title: Fact<{ value: string }>; sector: string | null; total_cost: Fact<{ display: string }>; duration: Fact<{ display: string }>;
    agency: Fact<{ value: string }>; beneficiaries: Fact<{ value: string }>; length_km: Fact<{ km: number }>; unit_cost?: { value: number; unit: string };
    location: {
      state: string | null; place: string | null; coordinates: { lat: number; lon: number; evidence: Evidence }[]; evidence: Evidence | null;
      in_north_east: boolean | null; point: [number, number] | null; precision: string | null; mismatch: { stated: string; found: string } | null;
      nearest_place: { name: string; state: string; km: number } | null; parks: Park[];
    };
  };
  cost_table: { unit: string | null; page: number; ok: boolean; sum: number; printed: number; difference: number; items: { label: string; value: number; page: number; quote: string }[] } | null;
  completeness: { score: number; items: Item[]; counts: Record<'met' | 'partial' | 'missing', number> };
  consistency: Check[]; risk: Risk; schemes: Scheme[]; pages: number; ocr_pages: number[]; skipped_pages: number[]; outcome: Outcome;
};
export type Claim = { claim: string; verdict: 'supported' | 'contradicted' | 'unsupported'; reason: string; evidence: Evidence | null };
export type Checked = { action: string; text: string; claims: Claim[]; supported: number; flagged: number };
export type Answer = Checked & { mode: 'ai' | 'quotes' | 'none'; error?: string };
export type Doc = DocRow & {
  result: Result;
  commentary: { mode: 'ai' | 'quotes'; model?: string; summary: Checked; notes: (Checked & { id: string; name: string })[]; error: string | null };
  questions: { id: number; asked_by: string; question: string; answer: Answer; created_at: string }[];
  decisions: { id: number; decision: DecisionCode; note: string; suggested: OutcomeCode; decided_by: string; created_at: string }[];
};
export type Bench = { claims: number; planted_errors: number; caught: number; missed: number; false_alarms: number; recall: number; precision: number; false_alarm_rate: number };
export type SystemInfo = {
  ai: { enabled: boolean; provider: string | null; model: string | null }; ocr: boolean; max_upload_mb: number; samples: string[]; demo_users: boolean;
  benchmark: { date: string; seeds: string; note: string; ragshield: Record<string, Bench>; dpr: Bench; paraphrase: Bench } | null;
  checklist: { name: string; source: string; source_url: string; as_of: string; note: string };
};
