/**
 * Skeleton loaders to prevent layout shift while fetching data.
 */
import { el } from "../core/utils.js";

export function createJobCardSkeleton() {
  return el("div", { class: "hh-job-card", "aria-hidden": "true" }, [
    el("div", { class: "flex gap-3 items-center" }, [
      el("div", { class: "hh-skeleton", style: "width:48px;height:48px;border-radius:12px;" }),
      el("div", { class: "flex flex-col gap-2", style: "flex:1;" }, [
        el("div", { class: "hh-skeleton", style: "width:60%;height:18px;" }),
        el("div", { class: "hh-skeleton", style: "width:38%;height:14px;" }),
      ]),
    ]),
    el("div", { class: "hh-skeleton", style: "width:80%;height:14px;" }),
    el("div", { class: "flex gap-2" }, [
      el("div", { class: "hh-skeleton", style: "width:70px;height:24px;border-radius:999px;" }),
      el("div", { class: "hh-skeleton", style: "width:85px;height:24px;border-radius:999px;" }),
      el("div", { class: "hh-skeleton", style: "width:60px;height:24px;border-radius:999px;" }),
    ]),
  ]);
}

export function createSkeletonList(count = 4, factory = createJobCardSkeleton) {
  const frag = document.createDocumentFragment();
  for (let i = 0; i < count; i += 1) frag.append(factory());
  return frag;
}
