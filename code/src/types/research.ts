export type SourceKey = 'scopus' | 'wos';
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
  createdAt: string;
  status: string;
  mode?: 'test' | 'custom' | 'full';
  limit?: number;
  authorize_retention?: boolean;
};
