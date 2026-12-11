"use client";

import {
  useId,
  useLayoutEffect,
  useRef,
  type FormEvent,
  type KeyboardEvent,
  type RefObject,
} from "react";
import { buttonStyles } from "@/components/ui/button";
import { ArrowUpIcon, StopIcon } from "@/components/ui/icons";

const MAX_HEIGHT_PX = 200;

type ComposerProps = {
  value: string;
  onValueChange: (value: string) => void;
  onSubmit: (question: string) => void;
  textareaRef?: RefObject<HTMLTextAreaElement | null>;
  placeholder?: string;
  busy?: boolean;
  /** Shown as a stop button while busy. */
  onStop?: () => void;
  rows?: number;
  autoFocus?: boolean;
};

export function Composer({
  value,
  onValueChange,
  onSubmit,
  textareaRef,
  placeholder = "e.g. Which customers ordered again within 30 days?",
  busy = false,
  onStop,
  rows = 2,
  autoFocus = false,
}: ComposerProps) {
  const id = useId();
  const ownRef = useRef<HTMLTextAreaElement>(null);
  const ref = textareaRef ?? ownRef;
  const question = value.trim();

  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, MAX_HEIGHT_PX)}px`;
    el.style.overflowY = el.scrollHeight > MAX_HEIGHT_PX ? "auto" : "hidden";
  }, [ref, value]);

  function submit() {
    if (question && !busy) onSubmit(question);
  }

  function onFormSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    submit();
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // keyCode 229: Safari reports IME-confirming Enter with isComposing=false.
    const composing = event.nativeEvent.isComposing || event.keyCode === 229;
    if (event.key === "Enter" && !event.shiftKey && !composing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <form
      onSubmit={onFormSubmit}
      className="flex items-end gap-3 rounded-composer border border-line-strong bg-surface py-3 pr-3 pl-4 shadow-composer transition-[border-color,box-shadow] duration-150 focus-within:border-teal-deep focus-within:shadow-composer-focus"
    >
      <label htmlFor={id} className="sr-only">
        Ask a question
      </label>
      <textarea
        ref={ref}
        id={id}
        rows={rows}
        autoFocus={autoFocus}
        value={value}
        onChange={(event) => onValueChange(event.target.value)}
        onKeyDown={onKeyDown}
        placeholder={placeholder}
        enterKeyHint="send"
        aria-describedby={`${id}-hint`}
        className="min-w-0 flex-1 resize-none overflow-hidden bg-transparent py-1.5 text-lead leading-normal text-ink outline-none placeholder:text-muted"
      />
      <span id={`${id}-hint`} className="sr-only">
        Press Enter to send, Shift+Enter for a new line.
      </span>
      {busy && onStop ? (
        <button
          type="button"
          onClick={onStop}
          aria-label="Stop answering"
          className={buttonStyles({ variant: "primary", size: "icon" })}
        >
          <StopIcon className="size-4" />
        </button>
      ) : (
        <button
          type="submit"
          disabled={!question || busy}
          aria-label="Send question"
          className={buttonStyles({ variant: "primary", size: "icon" })}
        >
          <ArrowUpIcon className="size-4" />
        </button>
      )}
    </form>
  );
}
