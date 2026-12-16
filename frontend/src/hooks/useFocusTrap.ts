import { useEffect, useRef, type RefObject } from "react";

const FOCUSABLE = [
  "a[href]",
  "button:not([disabled])",
  "input:not([disabled])",
  "select:not([disabled])",
  "textarea:not([disabled])",
  "[tabindex]:not([tabindex='-1'])",
].join(",");

let nextTrapId = 0;
const trapStack: number[] = [];

function focusableWithin(container: HTMLElement): HTMLElement[] {
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE)).filter(
    (element) =>
      element.getClientRects().length > 0 && element.getAttribute("aria-hidden") !== "true",
  );
}

/**
 * 弹层焦点陷阱：进入时保留触发元素，Tab 在弹层内循环，关闭后把焦点还给触发点。
 * 焦点位置在 render 时捕获，避免 autoFocus 先生效后把“触发元素”误记成弹层内元素。
 */
export function useFocusTrap<T extends HTMLElement>(
  initialFocusRef?: RefObject<HTMLElement | null>,
): RefObject<T> {
  const containerRef = useRef<T>(null);
  const trapId = useRef<number | null>(null);
  if (trapId.current === null) {
    trapId.current = nextTrapId++;
  }
  const previousFocus = useRef<HTMLElement | null>(
    typeof document !== "undefined" && document.activeElement instanceof HTMLElement
      ? document.activeElement
      : null,
  );

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const id = trapId.current;
    if (id === null) return;
    trapStack.push(id);
    const active = document.activeElement;
    const alreadyInside =
      active instanceof Node && container.contains(active);
    if (!alreadyInside) {
      const target = initialFocusRef?.current ?? focusableWithin(container)[0] ?? container;
      target.focus({ preventScroll: true });
    }

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Tab" || trapStack[trapStack.length - 1] !== id) return;
      const items = focusableWithin(container);
      if (items.length === 0) {
        event.preventDefault();
        container.focus({ preventScroll: true });
        return;
      }
      const first = items[0];
      const last = items[items.length - 1];
      const current = document.activeElement;
      if (event.shiftKey) {
        if (current === first || !(current instanceof Node) || !container.contains(current)) {
          event.preventDefault();
          last.focus();
        }
      } else if (current === last || !(current instanceof Node) || !container.contains(current)) {
        event.preventDefault();
        first.focus();
      }
    };

    document.addEventListener("keydown", onKeyDown, true);
    return () => {
      document.removeEventListener("keydown", onKeyDown, true);
      const index = trapStack.lastIndexOf(id);
      const wasTop = index === trapStack.length - 1;
      if (index >= 0) trapStack.splice(index, 1);
      const previous = previousFocus.current;
      if (wasTop && previous && document.contains(previous)) {
        previous.focus({ preventScroll: true });
      }
    };
  }, [initialFocusRef]);

  return containerRef;
}
