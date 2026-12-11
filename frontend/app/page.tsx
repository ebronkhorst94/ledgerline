import { ChatEmptyState } from "@/features/chat/components/chat-empty-state";

export default function Home() {
  return (
    <div className="flex flex-1 flex-col items-center justify-center px-4 pt-4 pb-10 sm:px-6 sm:py-12">
      <ChatEmptyState />
    </div>
  );
}
