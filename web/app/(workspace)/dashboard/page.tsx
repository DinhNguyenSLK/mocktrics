"use client";
import Link from "next/link";
import {
  BookOpen,
  Layers3,
  ArrowUpRight,
  ArrowRight,
  Code2,
  Monitor,
  Blocks,
} from "lucide-react";
import { useWorkspace } from "@/lib/workspace";
import { difficulties, types, label, Question } from "@/lib/api";
import { CandidateDashboard } from "./candidate-dashboard";

function Distribution({ questions }: { questions: Question[] }) {
  return (
    <section className="panel">
      <h2>Phân bổ theo vị trí</h2>
      <div className="legend">
        {Object.values(difficulties).map((name) => (
          <span key={name}>
            <i />
            {name}
          </span>
        ))}
      </div>
      {(["backend", "frontend"] as const).map((role) => {
        const items = questions.filter((q) => q.role === role);
        const counts = Object.entries(difficulties).map(([value, name]) => ({
          name,
          count: items.filter((q) => String(q.difficulty) === value).length,
        }));
        const Icon = role === "backend" ? Code2 : Monitor;
        return (
          <Link
            key={role}
            href={"/questions?role=" + role}
            className="distribution"
          >
            <div className="flex gap-2 items-center">
              <Icon size={17} />
              <b>{label(role)}</b>
              <b className="ml-auto">{items.length}</b>
            </div>
            <div className="bar">
              {counts.map(({ name, count }) => (
                <div key={name} hidden={!count} style={{ flex: count }} />
              ))}
            </div>
            <div className="flex justify-between muted text-xs">
              {counts.map(({ name, count }) => (
                <span key={name}>
                  {count} {name}
                </span>
              ))}
            </div>
          </Link>
        );
      })}
    </section>
  );
}
export default function Dashboard() {
  const { user } = useWorkspace();
  if (user.role === "candidate") return <CandidateDashboard />;
  return <AdminDashboard />;
}

function AdminDashboard() {
  const {
    catalog: { questions, competencies },
  } = useWorkspace();
  const groups = Object.entries(types).map(([id, title]) => ({
    id,
    title,
    count: questions.filter((q) => q.type === id).length,
  }));
  const [a, b] = groups.map((g) => (g.count / questions.length) * 100);
  const stats = [
    {
      icon: BookOpen,
      title: "Câu hỏi",
      value: questions.length,
      link: "/questions",
    },
    {
      icon: Layers3,
      title: "Năng lực",
      value: Object.keys(competencies).length,
      link: "#skills",
    },
    {
      icon: Blocks,
      title: "Loại câu hỏi",
      value: groups.length,
      link: "#categories",
    },
  ];
  return (
    <>
      <section className="heading">
        <div>
          <h1>Tổng quan</h1>
          <p>Phân bố câu hỏi phỏng vấn theo vị trí, độ khó và năng lực.</p>
        </div>
        <Link className="primary" href="/questions">
          Mở kho câu hỏi <ArrowRight size={17} />
        </Link>
      </section>
      <section className="stats">
        {stats.map(({ title, value, icon: Icon, link }) => (
          <Link key={title} href={link}>
            <span className="stat-icon">
              <Icon />
            </span>
            <div>
              <span>{title}</span>
              <strong>{value}</strong>
            </div>
            <ArrowUpRight size={18} className="ml-auto self-start" />
          </Link>
        ))}
      </section>
      <div className="charts">
        <Distribution questions={questions} />
        <section id="categories" className="panel">
          <h2>Loại câu hỏi</h2>
          <div className="donut-row">
            <div
              className="donut"
              style={{
                background: `conic-gradient(#0c8672 ${a}%,#6297cf ${a}% ${a + b}%,#ecb15d ${a + b}%)`,
              }}
            >
              <div>
                <strong>{questions.length}</strong>câu hỏi
              </div>
            </div>
            <div className="category">
              {groups.map((g) => (
                <Link key={g.id} href={"/questions?type=" + g.id}>
                  <i />
                  {g.title}
                  <b>{g.count}</b>
                </Link>
              ))}
            </div>
          </div>
        </section>
      </div>
      <section id="skills" className="panel">
        <div className="section-title">
          <h2>Năng lực theo vị trí</h2>
          <Link href="/questions">
            Xem kho <ArrowRight size={15} />
          </Link>
        </div>
        <div className="skills">
          {Object.entries(competencies)
            .map(([id, title]) => ({
              id,
              title,
              count: questions.filter((q) => q.competency_id === id).length,
            }))
            .sort((a, b) => b.count - a.count)
            .map(({ id, title, count }) => (
              <Link key={id} href={"/questions?competency=" + id}>
                <span className={"tag " + id.split(".")[0]}>
                  {label(id.split(".")[0])}
                </span>
                <span>{title}</span>
                <b>{count}</b>
              </Link>
            ))}
        </div>
      </section>
    </>
  );
}
