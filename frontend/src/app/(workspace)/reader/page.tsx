import { redirect } from "next/navigation";

export default async function ReaderPage({
  searchParams,
}: {
  searchParams: Promise<{ document?: string }>;
}) {
  const { document } = await searchParams;
  redirect(document ? "/summaries?document=" + encodeURIComponent(document) : "/summaries");
}