import { redirect } from "next/navigation";

// Keep old bookmarks working while the product uses one unified Q&A workspace.
export default function VoiceChatPage() { redirect("/qa"); }
