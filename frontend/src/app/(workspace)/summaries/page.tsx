import { LearningWorkspace } from "@/components/learning-workspace";

export default async function SummariesPage({
  searchParams,
}: {
  searchParams: Promise<{ document?: string }>;
}) {
  const { document } = await searchParams;
  return <LearningWorkspace initialDocumentId={document} initialSection="summaries" />;
}
