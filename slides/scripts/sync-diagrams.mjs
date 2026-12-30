import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const docsDir = resolve(root, '..', 'docs');
const targetDir = resolve(root, 'public', 'diagrams');

const overview = 'system_overview_diagram.html';
const useCases = [
  'cv_jd_analyzer_diagram.html',
  'interview_planner_diagram.html',
  'interview_agent_diagram.html',
  'coding_assessment_diagram.html',
  'single_grader_diagram.html',
  'grading_council_diagram.html',
  'coaching_memory_diagram.html',
];

// Use the shared 16:9 content area above the footer of the 1600 × 1000 diagrams.
const slideLayout = `
<style>
  body.embed-mode .diagram-frame {
    width: min(100vw, calc(100vh * 16 / 9));
    aspect-ratio: 16 / 9;
  }
  body.embed-mode #footer { display: none; }
</style>
<script>
  if (document.body.classList.contains('embed-mode')) {
    document.getElementById('diagram').setAttribute('viewBox', '16 25 1568 882');
  }
</script>`;

mkdirSync(targetDir, { recursive: true });
copyFileSync(resolve(docsDir, overview), resolve(targetDir, overview));
for (const file of useCases) {
  const html = readFileSync(resolve(docsDir, file), 'utf8');
  writeFileSync(resolve(targetDir, file), html.replace('</body>', slideLayout + '\n</body>'));
}
console.log(`Synced overview and ${useCases.length} use case diagrams to slides/public/diagrams/`);
