import { Suspense } from "react";
import { ChatThread } from "@/features/chat/components/chat-thread";

export default function ChatPage({ params }: PageProps<"/chat/[id]">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <ChatThread id={id} />
      ))}
    </Suspense>
  );
}
