export const TOPIC_LABELS: Record<string, string> = {
  arrays: "Arrays",
  "binary-search": "Binary search",
  concurrency: "Concurrency",
  dp: "Dynamic programming",
  graphs: "Graphs",
  "hash-map": "Hash map",
  heaps: "Heaps",
  intervals: "Intervals",
  oop: "OOP",
  stack: "Stack",
  strings: "Strings",
  "system-design": "System design",
  trees: "Trees",
};

export const FALLBACK_TOPICS: Array<{ label: string; slug: string }> = [
  { label: "Arrays", slug: "arrays" },
  { label: "Hash map", slug: "hash-map" },
  { label: "Stack", slug: "stack" },
  { label: "Strings", slug: "strings" },
  { label: "OOP", slug: "oop" },
  { label: "System design", slug: "system-design" },
];

export function formatTopic(slug: string): string {
  return (
    TOPIC_LABELS[slug] ??
    slug
      .replace(/-/g, " ")
      .replace(/^\w/, (ch) => ch.toUpperCase())
  );
}
