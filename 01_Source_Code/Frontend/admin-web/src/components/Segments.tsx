import { Children, useEffect, useLayoutEffect, useRef, type ComponentPropsWithoutRef } from "react";

const CHOSEN = ':is([aria-pressed="true"], [aria-current], [aria-selected="true"])';

/** Choices in one row. A pill lies under the chosen one; its two edges travel on their own, so it stretches towards the next. */
export function Segments({ as: Tag = "div", className = "", children, ...rest }: { as?: "div" | "nav" } & ComponentPropsWithoutRef<"div">) {
  const ref = useRef<HTMLDivElement>(null);
  const last = useRef<{ item: Element | null; left: number }>({ item: null, left: 0 });

  const place = () => {
    const row = ref.current;
    if (!row) return;
    const item = row.querySelector<HTMLElement>(CHOSEN);
    if (!item?.offsetWidth) {
      row.removeAttribute("data-way");
      last.current.item = null;
      return;
    }
    const left = item.offsetLeft;
    row.style.setProperty("--from", `${left}px`);
    row.style.setProperty("--to", `${row.clientWidth - left - item.offsetWidth}px`);
    if (item === last.current.item) return;
    row.dataset.way = left >= last.current.left ? "right" : "left";
    last.current = { item, left };
    // The chosen one is in sight, also when the row is longer than the phone.
    row.scrollLeft = left - 48;
  };

  useLayoutEffect(place);
  const count = Children.count(children);
  useEffect(() => {
    const watch = new ResizeObserver(place);
    watch.observe(ref.current!);
    // A word gets wider when its font arrives or its number grows, and the row may keep its width.
    for (const item of ref.current!.children) watch.observe(item);
    return () => watch.disconnect();
  }, [count]);

  return (
    <Tag ref={ref} className={`segments ${className}`} {...rest}>
      {children}
    </Tag>
  );
}
