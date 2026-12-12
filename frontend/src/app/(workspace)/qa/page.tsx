import { redirect } from "next/navigation";

export default async function QAPage({
  searchParams,
}: {
  searchParams: Promise<{ document?: string }>;
}) {
  const { document } = await searchParams;
  redirect(document ? "/ask?document=" + encodeURIComponent(document) : "/ask");
}