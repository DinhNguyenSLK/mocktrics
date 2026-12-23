import type { Catalog } from "./api";
const normalize = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .replaceAll("đ", "d");

interface Filters {
  role: string;
  level: string;
  type: string;
  skill: string;
  difficulty: string;
  query: string;
  semantic: boolean;
  matches?: string[];
}
export function visibleQuestions(
  { questions, competencies }: Catalog,
  { role, level, type, skill, difficulty, query, semantic, matches }: Filters,
) {
  const filtered = questions.filter(
    (q) =>
      (!role || q.role === role) &&
      (!level || q.level === level) &&
      (!type || q.type === type) &&
      (!skill || q.competency_id === skill) &&
      (!difficulty || String(q.difficulty) === difficulty),
  );
  const needle = normalize(query.trim());
  return semantic
    ? (matches || []).flatMap((id) =>
        filtered.filter((q) => q.question_id === id),
      )
    : filtered.filter((q) =>
        normalize(
          [
            q.question_id,
            q.text,
            competencies[q.competency_id],
            ...q.follow_up_hints,
          ].join(" "),
        ).includes(needle),
      );
}
