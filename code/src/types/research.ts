export type SourceKey = string;
export type ScientificProvider = {
  id: SourceKey; name: string; filename?: string; authentication?: string; documentation?: string;
  group: 'primary' | 'complementary'; selectable: boolean; implementation?: 'implemented' | 'planned';
  credentials_configured?: boolean; authentication_verified?: boolean; live_validated?: boolean;
  connection_state?: string; quota?: Record<string, string>; metadata_capabilities?: string[];
  journal_filters?: string[]; journal_limitation?: string; reasons?: string[]; message?: string;
};
export type ResearchDraft = {
  id: string;
  name: string;
  question: string;
  keywords: string[];
  genericExpression: string;
  scopusQuery: string;
  webOfScienceQuery: string;
  methodology: 'cienciometrica';
  sources: SourceKey[];
  overrides?: Record<SourceKey, string>;
  project_id?: string;
  question_id?: string;
  createdAt: string;
  status: string;
  mode?: 'test' | 'custom' | 'full';
  limit?: number;
  authorize_retention?: boolean;
  journal_articles_only?: boolean;
};
