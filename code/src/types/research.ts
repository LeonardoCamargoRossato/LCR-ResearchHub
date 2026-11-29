export type SourceKey = 'scopus' | 'wos';
export type ResearchDraft = {
  id: string; name: string; question: string; keywords: string[]; expression: string;
  methodology: 'cienciometrica'; sources: SourceKey[]; driveFolder: string;
  queries: { scopus: string; webOfScience: string }; createdAt: string; status: 'rascunho' | 'preparada';
};