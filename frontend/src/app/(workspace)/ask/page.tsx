import { LearningWorkspace } from "@/components/learning-workspace";

export default async function AskPage({
  searchParams,
}: {
  searchParams: Promise<{ document?: string }>;
}) {
  const { document } = await searchParams;
  return <LearningWorkspace initialDocumentId={document} initialSection="ask" />;
}
